"""동결된 두 게이지 값을 같은 808·801·778개에서 보호 정답과 BEST로 채점한다."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[key]="1"

import numpy as np
from scipy.special import expit
from cohorts import cohorts,table

HERE=Path(__file__).resolve().parent
V53=HERE.parents[2]
sys.path.insert(0,str(V53/"rounds"))
from common import atomic
from players_fit import joined
from training import latent,stars

MODELS=("S","candidate","S_direct_bms")
LAMPS=("EASY","HARD","HARD-EASY")


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def dump(value):
    return (json.dumps(value,indent=2,sort_keys=True,allow_nan=False,ensure_ascii=False)+"\n").encode()


def freeze(path, value):
    if path.exists() and path.read_bytes()!=dump(value):
        raise ValueError(f"최초 평가와 다른 입력 또는 집계 {path.name}")
    atomic(path,dump(value))


def cents(y):
    """std::round, 정수 센트. 음수에 대해서도 동률에서 0으로 향하지 않는다."""
    return np.copysign(np.floor(np.abs(y)*100+.5),y).astype(np.int64)


def thresholds(truth,j):
    if j==2:
        return np.zeros(len(truth),dtype=int)
    return np.select([truth<2500,truth<=2800],[30,20],default=0)


def band_masks(level):
    yield "all",np.ones(len(level),bool)
    yield "below25",level<2500
    yield "25to28",(level>=2500)&(level<=2800)
    yield "above28",level>2800
    for key,lo,hi in (("below1",-np.inf,100),("1to3",100,400),("4to14",400,1500),("15to23",1500,2400),("24to25",2400,2500)):
        yield key,(level>=lo)&(level<hi)


def official(md,targets,values,families,mask,worst_file):
    res={}
    private_rows=[]
    for j,lamp in enumerate(LAMPS):
        ok=np.isfinite(targets[:,j]) if j<2 else np.isfinite(targets).all(1)
        ids=np.flatnonzero(ok & mask)
        reference=cents(np.where(np.isfinite(targets[ids]),targets[ids],0))
        obs=reference[:,j] if j<2 else reference[:,1]-reference[:,0]
        level=reference[:,min(j,1)]
        tol=thresholds(obs,j)
        prediction=np.column_stack([m[ids,j] if j<2 else m[ids,1]-m[ids,0] for m in values])
        error=np.abs(prediction-obs[:,None])
        bands={}
        for label,choose in band_masks(level):
            count=int(choose.sum())
            group=dict(charts=count,strict_denominator=int(np.sum(choose&(tol>0))))
            if count:
                for k,model in enumerate(MODELS):
                    err=error[choose,k]
                    group[model]=dict(mae=float(err.mean()/100),median=float(np.median(err)/100),
                        p90=float(np.quantile(err,.9)/100),worst=float(err.max()/100),
                        strict=int(np.sum(choose&(error[:,k]<tol))) if j<2 else None)
            bands[label]=group
        res[lamp]=bands
        delta=(error[:,1]-error[:,0])/100
        f,idx=np.unique(families[ids],return_inverse=True)
        sums=np.bincount(idx,weights=delta);counts=np.bincount(idx)
        rng=np.random.default_rng(20261204+j)
        draw=rng.integers(0,len(f),size=(2500,len(f)))
        ci=np.quantile(sums[draw].sum(1)/counts[draw].sum(1),[.025,.975]).tolist()
        bands["all"]["candidate_minus_S"]={"better":int(np.sum(delta<0)),"worse":int(np.sum(delta>0)),
            "ties":int(np.sum(delta==0)),"families":len(f),"family_bootstrap_chart_mean_ci95":ci}
        for tag,order in (("worst",np.argsort(-error[:,1],kind="stable")),("regression",np.argsort(-delta,kind="stable"))):
            for i in order[:20]:
                private_rows.append((lamp,tag,md[ids[i]],int(obs[i]),*map(int,prediction[i]),*map(int,error[i])))
    with worst_file.open("w",newline="") as stream:
        writer=csv.writer(stream,delimiter="\t",lineterminator="\n")
        writer.writerow(("gauge","order","md5","reference_cents",*MODELS,*[x+"_error_cents" for x in MODELS]))
        writer.writerows(private_rows)
    return res


def best(run, md, target, mapping, values, groups):
    u,i,v=joined({"md":md})
    results={label:{} for label in groups}
    for j,lamp in enumerate(("easy","hard")):
        with np.load(run/("s_skill_"+lamp+".npz")) as z:
            strength,n,slope=z["x"],z["count"],z["a"]
        with np.load(run/"s_aux_-1.npz") as aux:
            a=aux[lamp]
            common=float(np.median(a[np.isfinite(a[:,0]),3]))
        valid=groups["original808"][i]&(n[u]>=8)
        people=u[valid];charts=i[valid];passed=v[valid]>=2+2*j
        public=np.isfinite(target[charts,j])
        near=public & (np.abs(stars(strength[people],mapping)-target[charts,j])<=1.)
        slope_for=np.where(public,slope[charts],common)
        loss=np.array([(expit(slope_for*(strength[people]-latent(m[:,j]/100.,mapping)[charts]))-passed)**2 for m in values])
        for tag,group in groups.items():
            for scope,eligible in (("public",public),("unrated",~public),("public_near",near)):
                take=eligible & group[charts]
                ii=charts[take]
                support=np.bincount(ii,minlength=len(md))
                row=dict(players=len(np.unique(people[take])),records=int(take.sum()),charts=int((support>0).sum()),
                    observed=float(passed[take].mean()))
                for k,model in enumerate(MODELS):
                    by=np.bincount(ii,weights=loss[k,take],minlength=len(md))
                    row[model]=dict(brier=float(loss[k,take].mean()),chart_brier=float(np.mean(by[support>0]/support[support>0])))
                results[tag][lamp+"_"+scope]=row
    return results


def run_evaluation(private):
    src=private/"fingerqueue-20261204"
    val=src/"validation";val.mkdir(parents=True,exist_ok=True)
    run=private/"repro/run"
    os.chdir(run)
    frozen=src/"frozen.json";pred=src/"predictions.tsv"
    spec=json.loads(frozen.read_bytes())
    if digest(pred)!=spec["predictions_sha256"]:
        raise ValueError("동결 예측 지문 불일치")
    md,fit,family,groups,scope=cohorts(private)
    native=run/"native_s.tsv"
    raw_bms=private/"tabletransfer/native.tsv"
    identity={str(p.relative_to(private)):digest(p) for p in (
        frozen,pred,native,raw_bms,run/"s_inputs.npz",run/"observations.zip",run/"s_skill_easy.npz",
        run/"s_skill_hard.npz",run/"s_aux_-1.npz",private/"tabletransfer/splits.tsv",
        private/"radarlearn-20261204/data/external/old-crosswalk.tsv")}
    expected=digest(native)=="4f3cff8add32a50d9c76135287bd6e7ca5fb0bed002825ed74e001e224117418" and digest(raw_bms)=="0f3c512166e7b4f457c8b049a2d7ec3986282fdd907c17190ce03fa88494391d"
    if spec["baseline"]!=digest(native): raise ValueError("모델이 지정한 S 기준 불일치")
    if not expected: raise ValueError("기존 S 원시 입력 지문 오류")
    if spec.get("fit_md5_file"):
        path=Path(spec["fit_md5_file"])
        if not path.is_absolute(): path=private/path
        if digest(path)!=spec["fit_md5_sha256"]: raise ValueError("동결된 훈련곡 목록 지문 불일치")
        ids={r["md5"] for r in table(path)}
        if ids!=set(md[fit]): raise ValueError("새 가중치 훈련곡 목록이 지정 1,568과 다름")
        identity[str(path.relative_to(private))]=digest(path)
    rows=table(pred)
    if tuple(rows[0].keys())!=("md5","candidate_easy","candidate_hard"): raise ValueError("후보의 헤더 오류")
    lookup={r["md5"]:r for r in rows}
    if set(lookup)!=set(md) or len(rows)!=len(md): raise ValueError("동결 2,835 MD5 불일치")
    proposed=np.array([[float(lookup[k][a]) for a in ("candidate_easy","candidate_hard")] for k in md])
    native_ids=np.loadtxt(native,usecols=0,dtype=str)
    if not np.array_equal(md,native_ids):raise ValueError("기존 시계 S 순서 불일치")
    prior=np.loadtxt(native,usecols=(1,2))
    original={r["md5"]:r for r in table(raw_bms)}
    product=np.array([[float(original[k][a]) for a in ("s_easy","s_hard")] for k in md])
    if not np.isfinite(proposed).all():raise ValueError("비유한 후보")
    no_easy=np.array([not int(original[k]["gauge_easy_available"]) for k in md])
    if not np.all(proposed[no_easy,0]==prior[no_easy,0]):raise ValueError("EASY 미지원 차분의 값이 바뀜")
    freeze(val/"receipt.json",identity)
    with np.load(run/"s_inputs.npz",allow_pickle=False) as d:
        targets,mapping=d["Y"],d["m"]
    values=tuple(map(cents,(prior,proposed,product)))
    player=best(run,md,targets,mapping,values,groups)
    results={}
    for tag,mask in groups.items():
        scores=official(md,targets,values,family,mask,val/(tag+"-worst.tsv"))
        key7={}
        for model in MODELS:
            a={lamp+"_mae":scores[lamp]["all"][model]["mae"] for lamp in LAMPS}
            for lamp in ("easy","hard"):
                for pop,tail in (("public","_brier"),("unrated","_unrated_brier")):
                    a[lamp+tail]=player[tag][lamp+"_"+pop][model]["brier"]
            key7[model]=a
        result=dict(scope=scope[tag],gauge=scores,BEST=player[tag],seven=key7,
            seven_regressions=[k for k,u in key7["S"].items() if key7["candidate"][k]>u+1.e-13],
            inversions={model:int(np.sum((m[:,0]>m[:,1])&mask)) for model,m in zip(MODELS,values,strict=True)})
        results[tag]=result
    expected=json.loads((V53/"generalize/results/decision.json").read_text())["comparison"]
    got=results["original808"]["seven"]["S"]
    for k,pair in expected.items():
        if round(got[k],5 if k.endswith("mae") else 7)!=pair[0]:
            raise ValueError("기존 7지표 재현 실패 "+k)
    abs_delta=np.abs(prior-product)
    output=dict(receipt=identity,cohorts=results,model_status=spec.get("eligibility",spec.get("development_pass")),
        evaluation_models=list(MODELS),direct_bms_vs_replay=dict(charts=len(md),
            absolute_max=abs_delta.max(0).tolist(),any_at_least_001=int((abs_delta.max(1)>=.01).sum()),
            cents_changed=[int(np.sum(x)) for x in (values[0]!=values[2]).T]),
        fitting_updates_in_evaluation=0)
    freeze(val/"result.json",output)
    return output


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--public",type=Path,help="개별 차분·선수값을 제거한 공개 결과 경로")
    args=p.parse_args()
    private=args.private.resolve()
    out=args.public.resolve() if args.public else None
    val=private/"fingerqueue-20261204/validation";val.mkdir(parents=True,exist_ok=True)
    with (val/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        result=run_evaluation(private)
        if out: freeze(out,result)
    for tag,row in result["cohorts"].items():
        print(tag,row["scope"]["charts"],row["seven_regressions"])
