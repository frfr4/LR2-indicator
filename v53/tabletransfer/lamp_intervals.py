"""Komasan의 EASY/HARD 보조 구간으로 손동작·게이지 모형을 원곡군 차단 대조한다."""
import argparse
from collections import defaultdict
import csv
import fcntl
import hashlib
import io
import inspect
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import parse_qs, urlsplit

import numpy as np
from scipy.optimize import minimize

from learn import records, resolve, split_fold, weights

HERE = Path(__file__).resolve().parent
LAMPS = ("easy","hard")
SOURCES = ("komasan", "walkure2020")
ROLES = {"historical_train","new_train"}
RIDGE = .1


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def encoded(x):
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def shared_sha():
    relevant="\n".join(inspect.getsource(fn) for fn in (records,resolve,split_fold,weights))
    return hashlib.sha256(relevant.encode()).hexdigest()


def atomic(path, content):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(content)
    os.replace(tmp,path)


def interval(text):
    value=str(text).strip().replace("−","-")
    m=re.fullmatch(r"(-?\d+(?:\.\d+)?)?\s*(?:\.{3}|…|～|~)\s*(-?\d+(?:\.\d+)?)?",value)
    if m and (m[1] or m[2]):
        lo=float(m[1]) if m[1] else -np.inf
        hi=float(m[2]) if m[2] else np.inf
        if lo>=hi:
            raise ValueError("역전되거나 빈 추정 구간")
        return lo,hi
    for pattern,lower in [(r"(?:>=|≥)\s*(-?\d+(?:\.\d+)?)",True),
                          (r"(?:<=|≤|<)\s*(-?\d+(?:\.\d+)?)",False),
                          (r"(-?\d+(?:\.\d+)?)\s*以上",True),
                          (r"(-?\d+(?:\.\d+)?)\s*(?:以下|未満)",False)]:
        match=re.fullmatch(pattern,value)
        if match:
            bound=float(match[1])
            return (bound,np.inf) if lower else (-np.inf,bound)
    return None


def labels(official, source, alias, n):
    y=np.full((n,2),np.nan)
    bounds=np.full((n,2,2),np.nan)
    totals={}
    for j,lamp in enumerate(LAMPS):
        exact=defaultdict(set); auxiliary=defaultdict(set)
        for r in official:
            k=r.get("md5")
            if k not in alias or r.get("entryType")!="chart":
                continue
            value=(r.get("clearDifficultyStarRatings") or {}).get(lamp)
            if value is not None and np.isfinite(float(value)):
                exact[alias[k]].add(float(value))
        invalid=0
        for r in json.loads((source/(lamp+".json")).read_bytes().decode("utf-8-sig")):
            k=r.get("md5")
            if k not in alias:
                continue
            b=interval(r.get("level"))
            if b:
                auxiliary[alias[k]].add(b)
            else:
                invalid+=1
        for i,vals in exact.items():
            if len(vals)==1: y[i,j]=next(iter(vals))
        for i,vals in auxiliary.items():
            if len(vals)==1: bounds[i,j]=next(iter(vals))
        totals[lamp]=dict(walkure_conflicts=sum(len(v)>1 for v in exact.values()),
                          auxiliary_conflicts=sum(len(v)>1 for v in auxiliary.values()),
                          invalid_or_unknown=invalid)
    return y,bounds,totals


def old_points(root, alias, n):
    points=np.full((n,2,2),np.nan)
    seen=[defaultdict(set),defaultdict(set)]
    counts=dict(rows=0,unique_md5=0,missing_md5=0,allowed_rows=0)
    unique=set()
    for name in ("insane","overjoy","satellite","second","stella"):
        path=root/("walkure2020-"+name+".csv")
        with path.open(encoding="utf-8-sig",newline="") as f:
            for r in csv.DictReader(f):
                counts["rows"]+=1
                key=parse_qs(urlsplit(r["URL"]).query).get("bmsmd5",[""])[0].lower()
                if not re.fullmatch(r"[0-9a-f]{32}",key):
                    counts["missing_md5"]+=1;continue
                unique.add(key)
                if key not in alias:continue
                counts["allowed_rows"]+=1
                for j,lamp in enumerate(LAMPS):
                    value=r[lamp.upper()].strip()
                    match=re.fullmatch(r"(-?)★(\d+(?:\.\d+)?)",value)
                    if match:seen[j][alias[key]].add(float(match[1]+match[2]))
    counts["unique_md5"]=len(unique)
    for j,lamp in enumerate(LAMPS):
        for i,v in seen[j].items():
            if len(v)==1:points[i,j,:]=next(iter(v))
        counts[lamp+"_conflicts"]=sum(len(v)>1 for v in seen[j].values())
        counts[lamp+"_unique_numeric"]=int(np.isfinite(points[:,j,0]).sum())
        counts[lamp+"_explicit_zero"]=int((points[:,j,0]==0).sum())
    return points,counts


def physical(rows):
    columns=[k for k in rows[0] if k.startswith("motion_")]
    motion=np.asarray([[float(r[k]) for k in columns] for r in rows])
    recovery=np.asarray([float(r["gauge_gain"]) for r in rows])
    poor=np.asarray([float(r["gauge_poor"]) for r in rows])
    available=np.asarray([int(float(r["gauge_easy_available"]))!=0 for r in rows])
    if not np.isfinite(motion).all() or not np.isfinite(recovery).all() or np.any(recovery<=0.) or not np.isfinite(poor).all():
        raise ValueError("원본 손동작·게이지 특징 오류")
    X=[np.column_stack([motion,1./recovery]),np.column_stack([motion,poor])]
    return X,available,columns


def optimize(fun,start,bounds=None):
    result=minimize(fun,start,method="L-BFGS-B",jac=True,bounds=bounds,
                    options=dict(maxiter=1400,ftol=1e-12,gtol=1e-8,maxls=40))
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError("최적화 실패: "+str(result.message))
    return result.x,int(result.nit)


def smooth(err):
    side=np.hypot(1.,err)
    return side-1.,err/side


def align(y,limits,family):
    finite=np.isfinite(limits).all(axis=1)&np.isfinite(y)
    x=limits[finite].mean(axis=1); t=y[finite]; f=family[finite]
    if len(set(f))<10 or not np.ptp(x):
        raise ValueError("눈금 정렬용 원곡군 또는 범위 부족")
    w=weights(f)
    center=float(w@x); spread=float(np.sqrt(w@((x-center)**2)))
    u=(x-center)/spread
    def loss(theta):
        e=theta[0]+theta[1]*u-t
        l,g=smooth(e)
        return w@l,np.array([w@g,(w*g)@u])
    a,_=optimize(loss,[float(np.median(t)),spread],[(None,None),(1e-8,None)])
    slope=a[1]/spread
    return np.array([a[0]-slope*center,slope]),int(finite.sum()),len(set(f))


def prepare(x):
    center=x.mean(axis=0);std=x.std(axis=0)
    std[std<1e-10]=1.
    return center,std


def fit_head(x,y,limits,f,auxiliary):
    point=np.isfinite(y)
    aux=(~point)&~np.isnan(limits).any(axis=1)
    a=x[point];v=y[point];wa=weights(f[point])
    if auxiliary:
        b=x[aux];lo,hi=limits[aux].T;wb=weights(f[aux])
        if not len(b):
            raise ValueError("사용 가능한 보조 구간 없음")
    def loss(theta):
        beta=theta[1:]
        resid=theta[0]+a@beta-v
        l,g=smooth(resid)
        grad=wa*g
        value=wa@l+.5*RIDGE*(beta@beta)
        slope=a.T@grad+RIDGE*beta
        intercept=grad.sum()
        if auxiliary:
            q=theta[0]+b@beta
            # 열린 끝을 포함해 가장 가까운 유효 구간 경계와의 부호 있는 거리.
            e=q-np.clip(q,lo,hi)
            side,d=smooth(e)
            value+=wb@side
            extra=wb*d
            slope+=b.T@extra;intercept+=extra.sum()
        return value,np.r_[intercept,slope]
    start=np.zeros(x.shape[1]+1);start[0]=np.median(v)
    return optimize(loss,start)


def fold_fit(xs,y,limits,family,available,tr):
    values={}
    for j,lamp in enumerate(LAMPS):
        keep=tr & (available if j==0 else True)
        x=xs[j][keep]; t=y[keep,j]; f=family[keep]
        center,std=prepare(x);z=(x-center)/std
        w0,it0=fit_head(z,t,limits[0][keep,j,:],f,False)
        values[lamp]=dict(center=center.tolist(),scale=std.tolist(),base=w0.tolist(),base_iterations=it0,
                          primary=int(np.isfinite(t).sum()),source_counts={})
        for tag,bound in zip(SOURCES,limits,strict=True):
            l=bound[keep,j,:]
            ab,n,ng=align(t,l,f)
            adjusted=ab[0]+ab[1]*l
            w1,it1=fit_head(z,t,adjusted,f,True)
            values[lamp][tag]=w1.tolist()
            values[lamp]["source_counts"][tag]=dict(align=ab.tolist(),overlap_charts=n,overlap_families=ng,
                auxiliary=int((~np.isfinite(t)&~np.isnan(l).any(axis=1)).sum()),iterations=it1,
                open_tails=int((~np.isnan(l).any(axis=1)&~np.isfinite(l).all(axis=1)).sum()))
    return values


def predict(model,xs):
    p=np.empty((len(xs[0]),2,1+len(SOURCES)))
    for j,lamp in enumerate(LAMPS):
        d=model[lamp]
        x=(xs[j]-np.asarray(d["center"]))/np.asarray(d["scale"])
        for k,kind in enumerate(("base",*SOURCES)):
            beta=np.asarray(d[kind])
            p[:,j,k]=beta[0]+x@beta[1:]
    return p


def metrics(y,p):
    use=np.isfinite(y)&np.isfinite(p)
    y=np.rint(100*y[use]);p=np.rint(100*p[use])
    if not len(y):return {"n":0}
    e=np.abs(p-y)/100.
    eligible=y<=2800
    return dict(n=len(y),mae=float(e.mean()),median=float(np.median(e)),p90=float(np.quantile(e,.9)),
                p95=float(np.quantile(e,.95)),worst=float(e.max()),strict_den=int(eligible.sum()),
                strict_hits=int(((abs(y-p)<np.where(y<2500,30,20))&eligible).sum()))


def score(y,p):
    result={lamp:metrics(y[:,j],p[:,j]) for j,lamp in enumerate(LAMPS)}
    # 격차는 EASY/HARD를 먼저 표시 0.01별로 맞춘 뒤 차를 평가한다.
    truth=np.diff(np.rint(y*100),axis=1).ravel()/100
    gap=np.diff(np.rint(p*100),axis=1).ravel()/100
    result["gap"]=metrics(truth,gap)
    for k in ("strict_hits","strict_den"):
        result["gap"].pop(k,None)
    bands={}
    for j,lamp in enumerate(LAMPS):
        band={}
        for tag,lo,hi in [("below_3",-np.inf,3),("3_8",3,8),("8_17",8,17),("17_25",17,25),("25_28",25,28.00001),("above_28",28.00001,np.inf)]:
            keep=(y[:,j]>=lo)&(y[:,j]<hi)
            band[tag]=metrics(y[keep,j],p[keep,j])
        bands[lamp]=band
    result["bands"]=bands
    return result


def passing(control,candidate):
    return all(candidate[k]["mae"]<control[k]["mae"] for k in (*LAMPS,"gap")) and all(
        candidate[k]["strict_hits"]>=control[k]["strict_hits"] and candidate[k]["p90"]<=control[k]["p90"] for k in LAMPS)


def original_oof(nested,prepared,keys,split):
    original=np.full((len(keys),2),np.nan)
    allowed={k:i for i,k in enumerate(keys) if split[k]["historical_set"]=="dev" and
             split[k]["old_fold"] in ("0","1","2","3") and split[k]["blocked_folds"]==split[k]["old_fold"]}
    with np.load(prepared,allow_pickle=False) as d:
        md=d["md"];dev=d["dev"];fold=d["fold"]
    manifest=json.loads((nested/"manifest.json").read_bytes())
    keep=dev&(fold!=4)
    for f in range(4):
        tag=f"select{f}";path=nested/(tag+".npz")
        if sha(path)!=manifest["splits"][tag]["sha256"]:raise ValueError("S OOF 서명 불일치")
        with np.load(path,allow_pickle=False) as z:
            tr=z["train"];va=z["val"];base=z["base"]
        if not np.array_equal(tr,keep&(fold!=f)) or not np.array_equal(va,keep&(fold==f)):
            raise ValueError("현재 fold·옛 fold4·808을 보호한 S가 필요합니다")
        for i in np.flatnonzero(va):
            k=md[i]
            if k in allowed:original[allowed[k]]=base[i]
    return original


def train(a):
    root=a.root
    keys_all,family_all,role,split,aliases_all,rows=resolve(root)
    active=np.flatnonzero(np.isin(role,list(ROLES)))
    alias_remap={idx:i for i,idx in enumerate(active)}
    aliases={k:alias_remap[i] for k,i in aliases_all.items() if i in alias_remap}
    keys=keys_all[active];family=family_all[active]; rows=[rows[i] for i in active]
    xs,available,columns=physical(rows)
    official=json.loads(a.entries.read_bytes())
    y,komasan,label_counts=labels(official,root/"komasan",aliases,len(active))
    historical,old_counts=old_points(root/"topcheck",aliases,len(active))
    limits=[komasan,historical]
    y[~available,0]=np.nan
    prepared=root.parent/"repro/run/s_inputs.npz"
    baseline=original_oof(a.nested,prepared,keys,split)
    baseline[~available,0]=np.nan
    identity={k:sha(v) for k,v in dict(source=Path(__file__),protocol=HERE/"komasan_protocol.md",
                       splits=root/"splits.tsv",native=root/"native.tsv",walkure=a.entries,strict_oof=a.nested/"manifest.json",prepared=prepared,
                       easy=root/"komasan/easy.json",hard=root/"komasan/hard.json").items()}
    identity.update({p.name:sha(p) for p in (root/"topcheck").glob("walkure2020-*.csv")})
    identity["shared_functions"]=shared_sha()
    stamp=hashlib.sha256(encoded(identity)).hexdigest()
    job=root/"lamp-intervals"/stamp;job.mkdir(exist_ok=True,parents=True)
    atomic(job/"identity.json",encoded(identity))
    result=dict(identity=stamp,protocol_sha256=identity["protocol"],development=len(keys),
                families=len(set(family)),label_conflicts=label_counts,old_source_counts=old_counts,
                partitions={},hyperparameter_searches=0,komasan_fits=0,walkure2020_fits=0,point_model_fits=0,
                alignment_fits=0,protected_numeric_labels_loaded=0)
    for rep in ("select","confirm","final"):
        ids=split_fold(family,rep) if rep!="final" else np.zeros(len(keys),dtype=int)
        out=np.full((len(keys),2,1+len(SOURCES)),np.nan)
        hits=np.zeros(len(keys),dtype=int)
        sizes=[]
        for fold in (range(4) if rep!="final" else [0]):
            test=ids==fold
            tr=~test if rep!="final" else np.ones(len(keys),dtype=bool)
            if rep!="final" and set(family[tr])&set(family[test]):
                raise ValueError("분할 원곡군 중복")
            path=job/(rep+str(fold)+".json")
            if path.exists():
                record=json.loads(path.read_bytes())
                if record["identity"]!=stamp or record["split"]!=rep+str(fold):raise ValueError("잘못된 중단점")
            else:
                record=dict(identity=stamp,split=rep+str(fold),columns=columns,model=fold_fit(xs,y,limits,family,available,tr))
                atomic(path,encoded(record))
            result["komasan_fits"]+=2;result["walkure2020_fits"]+=2;result["point_model_fits"]+=2;result["alignment_fits"]+=4
            sizes.append({lamp:{k:record["model"][lamp][k] for k in ("primary","base_iterations","source_counts")} for lamp in LAMPS})
            if rep!="final":
                out[test]=predict(record["model"],[x[test] for x in xs]);hits[test]+=1
        if rep=="final":
            result["final_training"]=sizes[0];result["weights_sha256"]=sha(path);continue
        if np.any(hits!=1):raise ValueError("중복 또는 누락 검증")
        out[~available,0,:]=np.nan
        plain,base=score(y,out[:,:,0]),score(y,baseline)
        block=dict(primary_only=plain,S_oof=base,folds=sizes,comparisons={})
        for i,source in enumerate(SOURCES,1):
            pooled=score(y,out[:,:,i]);adjusted=score(y,baseline+out[:,:,i]-out[:,:,0])
            block["comparisons"][source]=dict(pooled=pooled,S_plus_difference=adjusted,control_pass=passing(plain,pooled),S_pass=passing(base,adjusted))
        result["partitions"][rep]=block
        store=io.BytesIO()
        np.savez_compressed(store,md=keys,y=y,fold=ids,base=out[:,:,0],komasan=out[:,:,1],walkure2020=out[:,:,2],s=baseline)
        atomic(job/(rep+"-oof.npz"),store.getvalue())
    result["eligible"]={}
    delta={}
    for source in SOURCES:
        groups=[p["comparisons"][source] for p in result["partitions"].values()]
        result["eligible"][source]=all(p["control_pass"] and p["S_pass"] for p in groups)
        delta[source]=sum(p["S_plus_difference"][k]["mae"] for p in groups for k in (*LAMPS,"gap"))
    ok=[src for src in SOURCES if result["eligible"][src]]
    result["selected"]=min(ok,key=delta.get) if ok else None
    atomic(job/"result.json",encoded(result))
    if a.public:
        atomic(a.public,encoded(result))
    print(json.dumps(dict(job=str(job),eligible=result["eligible"],configurations=3),ensure_ascii=False))


def forecast(a):
    frozen=json.loads(a.weights.read_bytes())
    if frozen["split"]!="final0":raise ValueError("최종 동결 모형이 필요합니다")
    identity=json.loads(a.weights.with_name("identity.json").read_bytes())
    decision=json.loads(a.weights.with_name("result.json").read_bytes())
    if (decision["weights_sha256"]!=sha(a.weights) or
            ("shared_functions" in identity and identity["shared_functions"]!=shared_sha()) or
            hashlib.sha256(encoded(identity)).hexdigest()!=frozen["identity"] or
            sha(a.root/"splits.tsv")!=identity["splits"] or sha(a.root/"native.tsv")!=identity["native"]):
        raise ValueError("최종 동결 입력 지문 불일치")
    keys,_,roles,_,_,rows=resolve(a.root)
    i=np.flatnonzero(roles=="new_holdout")
    if not len(i):raise ValueError("보류 원곡군의 네이티브 자료 없음")
    rows=[rows[k] for k in i]
    xs,available,cols=physical(rows)
    if cols!=frozen["columns"]:raise ValueError("손동작 특징 불일치")
    p=predict(frozen["model"],xs)
    b=np.array([[float(r["s_easy"]),float(r["s_hard"])] for r in rows]);b[~available,0]=np.nan
    candidates=[b+p[:,:,j]-p[:,:,0] for j in range(1,1+len(SOURCES))]
    text=io.StringIO()
    w=csv.writer(text,delimiter="\t",lineterminator="\n");w.writerow(["md5","s_easy","s_hard",*[s+"_"+lamp for s in SOURCES for lamp in LAMPS]])
    w.writerows([k,*old,*c1,*c2] for k,old,c1,c2 in zip(keys[i],b,*candidates))
    payload=text.getvalue().encode()
    if a.out.exists() and a.out.read_bytes()!=payload:raise ValueError("기존 산출물과 충돌")
    atomic(a.out,payload)
    print("보류 대상 예측",len(i),"숫자 레이블 사용 0")


def smoke():
    for value,want in [("...2.0",(-np.inf,2)),("2.5...",(2.5,np.inf)),("-1.0...-0.0",(-1,0)),("未知",None)]:
        assert interval(value)==want
    rng=np.random.default_rng(239)
    x=rng.normal(size=(90,4));f=np.arange(90).astype(str);y=1+x[:,0]
    l=np.column_stack([y-.15,y+.15])
    l[0,0]=-np.inf;l[1,1]=np.inf
    t=y.copy();t[50:]=np.nan
    limits=[np.stack([l,l],axis=1)]*2
    models=fold_fit([x,x],np.column_stack([t,t]),limits,f,np.ones(90,bool),np.ones(90,bool))
    assert predict(models,[x,x]).shape==(90,2,3)
    assert models["hard"]["source_counts"]["walkure2020"]["auxiliary"]==40
    print("합성 양방향 열린 구간·누락·표준화·두 모형 동작 확인")


def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="command",required=True)
    t=s.add_parser("train");t.add_argument("root",type=Path);t.add_argument("entries",type=Path);t.add_argument("nested",type=Path)
    t.add_argument("--public",type=Path)
    h=s.add_parser("predict");h.add_argument("root",type=Path);h.add_argument("weights",type=Path);h.add_argument("out",type=Path)
    s.add_parser("smoke")
    a=p.parse_args();os.umask(0o077)
    if a.command=="smoke":smoke();return
    if a.root.resolve().is_relative_to(HERE.parents[1]) or (a.command=="predict" and a.out.resolve().is_relative_to(HERE.parents[1])):
        raise ValueError("원곡별 자료는 비공개 경로에만 저장합니다")
    if a.command=="predict":forecast(a);return
    with (a.root/"intervals.lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX);train(a)


if __name__=="__main__":main()
