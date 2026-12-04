"""공개 개발 곡군만 사용한 동결 타건열 모티프와 셔플 대조."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

for var in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[var]="1"
import numpy as np
import scipy
from scipy.linalg import solve
from features import HERE, PROTOCOL, SHA_PROTOCOL, load_features, sha

V53=HERE.parents[1]
MODES=("ordered","shuffled")
GAUGES=("easy","hard","gap")


def fit(x, target, family, known, ridge):
    _,group,n=np.unique(family[known],return_inverse=True,return_counts=True)
    w=1./n[group]
    w/=w.sum()
    origin=np.average(x[known],axis=0,weights=w)
    sd=np.sqrt(np.average((x[known]-origin)**2,axis=0,weights=w))
    scale=np.where(sd>1.e-12,sd,1.)
    z=np.column_stack((np.ones(len(x)),(x-origin)/scale))
    a=z[known]
    gram=a.T@(w[:,None]*a)
    coeff=solve(gram+ridge*np.eye(len(gram)),a.T@(w*target[known]),assume_a="pos")
    return z@coeff, (origin,scale,coeff)


def metrics(y,p):
    y=np.rint(y*100)
    p=np.rint(p*100)
    out={}
    for j,key in enumerate(GAUGES):
        ref=y[:,j] if j<2 else y[:,1]-y[:,0]
        pred=p[:,j] if j<2 else p[:,1]-p[:,0]
        level=y[:,min(j,1)]
        ok=np.isfinite(ref)
        out[key]={}
        for name,band in (("all",ok),("below4",level<400),("4_to_15",(level>=400)&(level<1500)),
                          ("15_to_25",(level>=1500)&(level<2500)),("25_to_28",(level>=2500)&(level<=2800)),
                          ("above28",level>2800)):
            mask=ok&band
            e=np.abs(ref[mask]-pred[mask])
            group={"n":int(mask.sum())}
            if group["n"]:
                group.update(mae=float(e.mean()/100),median=float(np.median(e)/100),
                             p90=float(np.quantile(e,.9)/100),p95=float(np.quantile(e,.95)/100),worst=float(e.max()/100))
            if j<2:
                allowed=ref[mask]<=2800
                group.update(strict=int(np.sum(allowed&(e<np.where(ref[mask]<2500,30,20)))),
                             strict_eligible=int(allowed.sum()))
            out[key][name]=group
    return out


def run(prepared,nested,scratch):
    if scratch.resolve().is_relative_to(V53.parent):
        raise ValueError("특징과 계수는 Git 밖에 보관하세요")
    ids,all_x,feature_key=load_features(prepared/"clocks",scratch)
    with np.load(prepared/"s_inputs.npz",allow_pickle=False) as meta:
        if not np.array_equal(ids,meta["md"]):raise ValueError("시계와 개발 분할의 곡 순서가 다릅니다")
        keep=meta["dev"]&(meta["fold"]!=4)
        families=meta["family"][keep]
    if (keep.sum(),len(set(families)))!=(1640,1128):raise ValueError("개발 분할 수가 다릅니다")
    x=all_x[keep]
    public=V53/"generalize/results/lamps.tsv.gz"
    wanted=set(ids[keep])
    with gzip.open(public,"rt") as f:
        refs={r["md5"]:[float(r["reference_"+g].replace("NA","nan")) for g in GAUGES[:2]]
              for r in csv.DictReader(f,delimiter="\t") if r["development"]=="1" and r["md5"] in wanted}
    y=np.array([refs[k] for k in ids[keep]])
    if tuple(np.isfinite(y).sum(0))!=(795,785):raise ValueError("사용한 공개값 수가 다릅니다")
    manifest=json.loads((nested/"manifest.json").read_text())
    tags=[phase+str(f) for phase in ("select","confirm") for f in range(4)]
    identity=dict(protocol=SHA_PROTOCOL,features=feature_key,code=sha(Path(__file__)),numpy=np.__version__,
                  scipy=scipy.__version__,labels=sha(public),partitions={tag:sha(nested/(tag+".npz")) for tag in tags})
    cache=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    work=scratch/cache
    work.mkdir(mode=0o700,parents=True,exist_ok=True)
    result={"gauges":{},"checked_charts":len(ids),"trained_charts":len(y),"trained_families":len(set(families)),
            "protocol_sha256":SHA_PROTOCOL,"features_per_input":x.shape[-1],"new_settings":2,
            "candidate_gauge_fold_fits":16,"control_gauge_fold_fits":16,
            "charts_with_order_sensitive_features":int(np.any(all_x[:,0,5:]!=all_x[:,1,5:],axis=1).sum())}
    ridge=float(json.loads(PROTOCOL.read_text())["ridge"])
    for phase in ("select","confirm"):
        pred={mode:np.full_like(y,np.nan) for mode in ("S",*MODES)}
        seen=np.zeros(len(y),int)
        for fold in range(4):
            tag=phase+str(fold)
            if manifest["splits"][tag]["sha256"]!=identity["partitions"][tag]:
                raise ValueError("중첩 기준 S SHA 불일치")
            with np.load(nested/(tag+".npz"),allow_pickle=False) as base_archive:
                tr,va=base_archive["train"],base_archive["val"]
                if (tr&va).any() or not np.array_equal(tr|va,keep):raise ValueError("보호 곡군 포함")
                tr,va=tr[keep],va[keep]
                if set(families[tr])&set(families[va]):raise ValueError("원곡군 중복")
                base=base_archive["base"][keep]
            seen+=va
            pred["S"][va]=base[va]
            set_file=work/(tag+".npz")
            if not set_file.exists():
                saved={}
                for m,mode in enumerate(MODES):
                    estimate=base[va].copy()
                    for j,g in enumerate(GAUGES[:2]):
                        known=tr&np.isfinite(y[:,j])
                        correction,state=fit(x[:,m],y[:,j]-base[:,j],families,known,ridge)
                        estimate[:,j]+=correction[va]
                        for key,value in zip(("center","scale","beta"),state):
                            saved[f"{mode}_{g}_{key}"]=value
                    saved[mode]=estimate
                with tempfile.NamedTemporaryFile(dir=work,delete=False) as out:np.savez_compressed(out,**saved)
                os.replace(out.name,set_file)
            with np.load(set_file,allow_pickle=False) as data:
                for mode in MODES:pred[mode][va]=data[mode]
        if not (seen==1).all() or not all(np.isfinite(v).all() for v in pred.values()):
            raise ValueError("교차검증 예측 누락 또는 중복")
        result["gauges"][phase]={mode:metrics(y,v) for mode,v in pred.items()}
    def gate(base,new):
        return (all(new[g]["all"]["mae"]<base[g]["all"]["mae"] for g in GAUGES) and
                all(new[g]["all"]["strict"]>=base[g]["all"]["strict"] for g in GAUGES[:2]))
    phases=list(result["gauges"].values())
    result["gate"]={m:all(gate(p["S"],p[m]) for p in phases) for m in MODES}
    result["chronology_test"]=all(sum(p["ordered"][g]["all"]["mae"] for g in GAUGES)<
                                  sum(p["shuffled"][g]["all"]["mae"] for g in GAUGES) for p in phases)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","nested","scratch"):parser.add_argument(name,type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    print(json.dumps(run(args.prepared,args.nested,args.scratch),indent=2,ensure_ascii=False,allow_nan=False))
