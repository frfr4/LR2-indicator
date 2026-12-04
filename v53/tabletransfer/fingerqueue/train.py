"""두 시간 배정의 게이지 잔차를 원곡 단위로 적합하고 선택한 모형 하나를 동결한다."""
import argparse
import fcntl
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

for env in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[env] = "1"
import numpy as np
from scipy.linalg import solve

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from anchor_strict import targets
from anchor_native import rounded
from learn import ALLOWED, atomic, put_npz, records, sha, weights, write_json

GAUGES = ("easy","hard")
ARMS = ("together","independent")
SPECS = list(itertools.product(("60","85","110","145","all"),(.03,.3,3.,30.),("l2","huber")))


def metrics(y,p):
    truth, pred = rounded(y),rounded(p)
    error = np.abs(pred-truth)
    result = {"mae":[float(v) for v in np.nanmean(error/100,axis=0)]}
    gap = (pred[:,1]-pred[:,0])-(truth[:,1]-truth[:,0])
    result["mae"].append(float(np.nanmean(abs(gap)/100)))
    upper = (truth>=2500)&(truth<=2800)
    lower = truth<2500
    hits = ((error<20)&upper)|((error<30)&lower)
    result.update(hits=hits.sum(0).tolist(),den=(upper|lower).sum(0).tolist(),
                  upper_hits=(hits&upper).sum(0).tolist(),upper_n=upper.sum(0).tolist())
    return result


def objective(candidate,base):
    ratios=np.array(candidate["mae"])/base["mae"]
    lost=(np.array(base["hits"])-candidate["hits"])/base["den"]
    return float(np.mean(ratios)+np.mean(lost))


def gate(c,b):
    return (all(x<y for x,y in zip(c["mae"],b["mae"])) and
            all(x>=y for x,y in zip(c["hits"],b["hits"])) and
            all(x>=y for x,y in zip(c["upper_hits"],b["upper_hits"])))


def fit(x,residual,family,ridge,loss):
    w=weights(family)
    mean=w@x
    scale=np.sqrt(w@((x-mean)**2))
    scale[scale<1.e-10]=1.
    z=np.column_stack((np.ones(len(x)),(x-mean)/scale))
    ident=ridge*np.eye(z.shape[1])
    b=np.zeros(z.shape[1])
    for _ in range(200):
        influence=w if loss=="l2" else w/np.maximum(1.,abs(residual-z@b))
        new=solve(z.T@(influence[:,None]*z)+ident,z.T@(influence*residual),assume_a="pos")
        if loss=="l2" or abs(new-b).max()<1e-9:
            return mean,scale,new
        b=new
    raise RuntimeError("Huber 적합 미수렴")


def apply(x,coef):
    center,scale,b=coef
    return b[0]+((x-center)/scale)@b[1:]


def cpp_check(raw,cpp_coeff,baseline,python,job):
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        exe=Path(tmp)/"infer"
        subprocess.run(["c++","-O2","-ffp-contract=off","-std=c++17",str(HERE/"infer.cpp"),"-o",str(exe)],check=True)
        s=io.StringIO();print(raw.shape[1],file=s)
        for center,scale,b in cpp_coeff:
            print(format(b[0],".17g"),file=s)
            np.savetxt(s,np.column_stack((center,scale,b[1:])),fmt="%.17g")
        np.savetxt(s,np.column_stack((baseline,raw)),fmt="%.17g")
        replay=np.loadtxt(io.StringIO(subprocess.check_output([exe],input=s.getvalue(),text=True)))
    delta=float(np.max(abs(python-replay)))
    if delta>1e-9 or np.any(rounded(python)!=rounded(replay)):raise ValueError("C++ 원시값 또는 표시 불일치")
    return delta


def run(p):
    out=p/"fingerqueue-20261204"
    nested=p/"tabletransfer/nested-s"
    entries=p/"inputs/entries.json"
    native=p/"repro/run/native_s.tsv"
    labels=p/"tabletransfer/splits.tsv"
    signatures={f.name:sha(f) for f in (HERE/"protocol.md",HERE/"train.py",HERE/"measure.cpp",HERE/"infer.cpp",
                HERE.parent/"anchor_strict.py",HERE.parent/"anchor_native.py",HERE.parent/"learn.py",
                out/"features.tsv",out/"features.json",native,entries,labels,nested/"manifest.json")}
    manifest=json.loads((nested/"manifest.json").read_bytes())
    folds={}
    for tag in [f"{r}{i}" for r in ("select","confirm") for i in range(4)]+["final"]:
        path=nested/(tag+".npz")
        if sha(path)!=manifest["splits"][tag]["sha256"]:raise ValueError("S 중첩 지문")
        with np.load(path) as d: folds[tag]={k:d[k] for k in ("md5","family","train","val","base")}
    md,fam=folds["final"]["md5"],folds["final"]["family"]
    split={r["md5"]:r for r in records(labels)}
    if len(md)!=1568 or len(set(fam))!=1071 or any(split[k]["role"] not in ALLOWED or split[k]["family"]!=f for k,f in zip(md,fam)):
        raise ValueError("허용 원곡군 불일치")
    for f in folds.values():
        if not (np.array_equal(f["md5"],md) and np.array_equal(f["family"],fam)):raise ValueError("분할 순서")
        if set(fam[f["train"]]) & set(fam[f["val"]]):raise ValueError("원곡 겹침")
    y=targets(entries,md,split)
    if np.isfinite(y).sum(0).tolist()!=[744,735]:raise ValueError("정답 분모")
    rows=records(out/"features.tsv")
    keys=[r["md5"] for r in rows]; lookup={k:i for i,k in enumerate(keys)}
    if len(lookup)!=2835 or keys!=np.loadtxt(native,usecols=0,dtype=str).tolist():raise ValueError("실물 식별자")
    cols=list(rows[0])[1:]
    all_x=np.array([[float(r[c]) for c in cols] for r in rows])
    if not np.isfinite(all_x).all() or (all_x<0).any():raise ValueError("특징 범위")
    x=all_x[[lookup[k] for k in md]]
    sid=hashlib.sha256(json.dumps(signatures,sort_keys=True).encode()).hexdigest()
    job=out/"fits"/sid;job.mkdir(parents=True,exist_ok=True)
    runs={}
    def columns(arm,spec):
        return np.array([i for i,c in enumerate(cols) if c.startswith(arm+"_") and
                         (spec[0]=="all" or c.split("_")[1]==spec[0])])
    def load_fit(tag,arm,n):
        key=f"{tag}-{arm}-{n}"
        f=folds[tag];spec=SPECS[n];ix=columns(arm,spec)
        file=job/(key+".npz")
        if not file.exists():
            coefs={}
            for j,g in enumerate(GAUGES):
                active=f["train"] & np.isfinite(y[:,j])
                a,b,c=fit(x[active][:,ix],y[active,j]-f["base"][active,j],fam[active],spec[1],spec[2])
                for col,v in zip(("center","scale","coef"),(a,b,c)):coefs[g+"_"+col]=v
            put_npz(file,**coefs)
        with np.load(file) as d:
            result=[tuple(d[g+"_"+k] for k in ("center","scale","coef")) for g in GAUGES]
        if not all(np.isfinite(v).all() for part in result for v in part):raise ValueError("계수 불일치")
        runs[key]=sha(file)
        return result
    def oof(rep,arm,n):
        score=np.full_like(y,np.nan)
        baseline=np.full_like(y,np.nan)
        count=np.zeros(len(y),int)
        ix=columns(arm,SPECS[n])
        for i in range(4):
            tag=rep+str(i);f=folds[tag];v=f["val"]
            coeff=load_fit(tag,arm,n)
            for g in range(2):
                score[v,g]=f["base"][v,g]+apply(x[v][:,ix],coeff[g])
            baseline[v]=f["base"][v];count[v]+=1
        if not np.all(count==1):raise ValueError("OOF 분모")
        return metrics(y,score),metrics(y,baseline)
    ranking=[];best={};public={"specs_per_arm":len(SPECS),"partitions":{}}
    for arm in ARMS:
        trials=[]
        for n,spec in enumerate(SPECS):
            c,b=oof("select",arm,n);cost=objective(c,b)
            trials.append((cost,n,c,b));ranking.append([arm,n,*spec,cost,*c["mae"],*c["hits"],*c["upper_hits"]])
        _,n,c,b=min(trials,key=lambda e:(e[0],e[1]))
        checked,base=oof("confirm",arm,n)
        best[arm]=n
        public["partitions"][arm]=dict(spec=SPECS[n],spec_id=n,select=dict(candidate=c,S=b),confirm=dict(candidate=checked,S=base),
            passed=gate(c,b) and gate(checked,base))
    arm="together";n=best[arm];ix=columns(arm,SPECS[n]);coeff=load_fit("final",arm,n)
    baseline=np.loadtxt(native,usecols=(1,2))
    z=all_x[:,ix]
    predicted=baseline+np.column_stack([apply(z,c) for c in coeff])
    delta=cpp_check(z,coeff,baseline,predicted,job)
    availability={r["md5"]:int(r["gauge_easy_available"]) for r in records(p/"tabletransfer/native.tsv")}
    for i,k in enumerate(keys):
        if not availability[k]: predicted[i,0]=baseline[i,0]
    data="md5\tcandidate_easy\tcandidate_hard\n"+"".join(f"{k}\t{a:.17g}\t{b:.17g}\n" for k,(a,b) in zip(keys,predicted))
    fit_ids="md5\n"+"".join(k+"\n" for k in md)
    files={"predictions.tsv":data.encode(),"fit_md5.tsv":fit_ids.encode()}
    passing=public["partitions"][arm]["passed"]
    frozen=dict(protocol=signatures["protocol.md"],baseline=sha(native),identity=sid,selected=list(SPECS[n]),
                predictions_sha256=hashlib.sha256(files["predictions.tsv"]).hexdigest(),fit_md5_file="fingerqueue-20261204/fit_md5.tsv",
                fit_md5_sha256=hashlib.sha256(files["fit_md5.tsv"]).hexdigest(),eligibility="pass" if passing else "research_only")
    for filename,record in (("identity.json",signatures),("receipts.json",runs)):
        receipt=job/filename
        if not receipt.exists():
            write_json(receipt,record)
        elif json.loads(receipt.read_bytes())!=record:
            raise ValueError("기존 체크포인트 지문 불일치: "+filename)
    text="arm\tid\tperiod_ms\tridge\tloss\tselection_loss\teasy_mae\thard_mae\tgap_mae\teasy_hits\thard_hits\teasy_upper\thard_upper\n"
    text+="".join("\t".join(map(str,row))+"\n" for row in ranking)
    registration=out/"frozen.json"
    if registration.exists():
        previous=json.loads(registration.read_bytes())
        old_job=out/"fits"/previous["identity"]
        checked=dict(frozen,identity=previous["identity"])
        previous_sources=json.loads((old_job/"identity.json").read_bytes())
        if (checked!=previous or runs!=json.loads((old_job/"receipts.json").read_bytes())
                or any(previous_sources[k]!=v for k,v in signatures.items() if k!="train.py")
                or any((out/k).read_bytes()!=v for k,v in files.items())
                or (out/"settings.tsv").read_bytes()!=text.encode()):
            raise ValueError("동결 입력·계수·선발·예측 충돌")
        if sid!=previous["identity"]:
            write_json(job/"replay.json",dict(original=previous["identity"],replay=sid,
                       matching_fold_checkpoints=len(runs),matching_predictions=len(keys)))
        print("동결 원곡 분할 체크포인트와 예측 재현",len(runs),len(keys),flush=True)
        return
    for name,content in files.items():atomic(out/name,content)
    atomic(out/"settings.tsv",text.encode())
    public.update(training_charts=len(md),training_families=len(set(fam)),distinct_specs=len(ranking),fresh_fit_count=2*len(runs),
                  select_fits=len(ranking)*4*2,confirm_fits=len(ARMS)*4*2,final_fits=2,
                  cpp_raw_cells=int(predicted.size),cpp_max_abs=delta,predictions=frozen["predictions_sha256"],
                  settings_sha256=sha(out/"settings.tsv"),receipts_sha256=sha(job/"receipts.json"),identity=sid)
    write_json(out/"training.json",public)
    write_json(registration,frozen)
    print(json.dumps(public,ensure_ascii=False),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    args=parser.parse_args()
    with (args.private/"fingerqueue.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run(args.private.resolve())
