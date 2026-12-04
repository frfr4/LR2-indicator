"""고정 S 설계에서 보조 정답 사용 여부와 강건 재가중 단위를 분리한다."""
import argparse
import csv
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import scipy
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import nnls

HERE=Path(__file__).resolve().parent
V53=HERE.parents[1]
sys.path.insert(0,str(V53/"deeprecovery"))
from movement_inputs import BLEND, MODEL, Spec, common, design, ensure_aux, infer, learn, predict, stars
from training import kernel, latent

ARMS=("S","public","aligned","public_aligned")


def aligned_model(model, d, j, train, aux, spec):
    """원래 모형의 공개 표준화와 독립 격차 모형을 그대로 쓴다."""
    mu,scale,center,original_alpha,original_cost=model
    truth=d["Y"][:,j]
    known=train & np.isfinite(truth)
    extra=train & ~known & np.isfinite(aux[:,0]) & (spec.aux>0.)
    use=known|extra
    gauge=d["F"][j,use]
    gram=kernel(center,center,spec.gamma,spec.linear)
    y=np.where(known,truth,aux[:,0])[use]
    target=np.column_stack((y,latent(y,d["m"])))
    base=(1+1000/(d["pop"][use]+1))**.30
    if np.any(extra):
        base[extra[use]]*=(1+60/aux[extra,2])/spec.aux
    base=base**spec.gain
    diag=base
    for _ in range(4):
        factor=cho_factor(gram+np.diag(spec.ridge*diag))
        solved=cho_solve(factor,np.column_stack((target,gauge)))
        yt,ft=solved[:,:2],solved[:,2:]
        root=np.linalg.cholesky(gauge.T@ft+np.eye(gauge.shape[1]))
        price=np.array([nnls(root.T,np.linalg.solve(root,rhs))[0] for rhs in (gauge.T@yt).T]).T
        alpha=yt-ft@price
        fitted=gram@alpha+gauge@price
        branch=BLEND[j]
        prediction=(1-branch)*fitted[:,0]+branch*stars(fitted[:,1],d["m"])
        diag=base*np.hypot(1.,(y-prediction)/((1+j)*spec.robust))
    # The separately fitted EASY gap contribution stays identical.
    coef=original_alpha.copy(); costs=original_cost.copy()
    coef[:,:2]=alpha;costs[:,:2]=price
    return mu,scale,center,coef,costs


def fold_fit(d,repeat,fold,root):
    g=common.folds(d,repeat);dev=d["dev"]
    train=dev & (g!=fold)
    test=dev & (g==fold) if fold>=0 else np.ones(len(dev),bool)
    if fold>=0 and set(d["family"][train])&set(d["family"][test]):raise ValueError("곡군 누출")
    auxiliary=ensure_aux(d,g,repeat,fold,root)
    y=d["Y"].copy();y[~train]=np.nan
    part={arm:[] for arm in ARMS}
    prior=[];counts=[]
    with np.load(auxiliary) as aux:
        for j,gauge in enumerate(("easy","hard")):
            a=aux[gauge]
            if np.isfinite(a[~train,0]).any():raise ValueError("보조값 누출")
            target=y[:,j];gap=y[:,1] if j==0 else None
            f=d["F"][j]
            old=Spec("none")
            old_z,old_w=design(d,j,old)
            r=learn(old_z,old_w,f,j,old,d["pop"],target,train,d["m"],a,gap)
            prior.append(infer(old_z[test],f[test],r,old))
            z,w=design(d,j,MODEL)
            for name,alternative,s in [("S","aligned",MODEL),("public","public_aligned",replace(MODEL,aux=0.))]:
                model=learn(z,w,f,j,s,d["pop"],target,train,d["m"],a,gap)
                part[name].append(infer(z[test],f[test],model,s))
                adjusted=aligned_model(model,d,j,train,a,s)
                part[alternative].append(infer(z[test],f[test],adjusted,s))
            counts.append([repeat,fold,gauge,int(np.isfinite(target).sum()),
                           int(np.isfinite(a[train,0]).sum()),int(test.sum())])
    if fold>=0:
        prior_values=predict(prior,d["m"],.65,.5,.5)
    else:
        # Deployed R reference is independently decoded and fixed before full inference.
        prior_values=np.loadtxt("native_s.tsv",usecols=(3,4))
        if not np.array_equal(np.loadtxt("native_s.tsv",usecols=0,dtype=str),d["md"]):raise ValueError("C++ 기준 순서 불일치")
    p=np.array([.8*predict(part[arm],d["m"],*BLEND)+.2*prior_values for arm in ARMS])
    p[:,d["L"][test,34]<50,0]=-1.
    return test,p,counts


def evaluate(pred,truth,family):
    rounded=np.rint(pred*100)
    target=np.rint(truth*100)
    errs=rounded-target
    e=np.column_stack((errs,errs[:,1]-errs[:,0]))*.01
    m={}
    for j,name in enumerate(("easy","hard","gap")):
        t=np.isfinite(e[:,j]);abs_e=np.abs(e[t,j])
        m[name]=dict(n=int(t.sum()),families=len(np.unique(family[t])),mae=float(abs_e.mean()),
                     median=float(np.median(abs_e)),p90=float(np.quantile(abs_e,.9)),worst=float(abs_e.max()))
        if j<2:
            group=truth[t,j]<=28
            hits=np.abs(errs[t,j])<np.where(truth[t,j]<25,30,20)
            m[name].update(strict=int(np.count_nonzero(group&hits)),strict_eligible=int(group.sum()))
    return m,e


def passed(a,b):
    return (all(a[g]["mae"]<b[g]["mae"] for g in a) and
            all(a[g]["strict"]>=b[g]["strict"] for g in ("easy","hard")))


def contrasts(errors,truth,fams,rep):
    rows=[]
    # Main effects at both levels, plus the interaction of the two choices.
    for j,target in enumerate(("easy","hard","gap")):
        valid=np.isfinite(errors["S"][:,j])
        bands=[("all",valid)]
        if j<2:
            y=truth[:,j]
            bands.extend((band,valid&mask) for band,mask in [
                ("<4",y<4),("4..<15",(y>=4)&(y<15)),("15..<25",(y>=15)&(y<25)),
                ("25..28",(y>=25)&(y<=28)),(">28",y>28)])
        for band,t in bands:
            if not np.any(t):continue
            obs={arm:np.abs(error[t,j]) for arm,error in errors.items()}
            differences={"public_minus_S":obs["public"]-obs["S"],
                         "public_aligned_minus_aligned":obs["public_aligned"]-obs["aligned"],
                         "aligned_minus_S":obs["aligned"]-obs["S"],
                         "public_aligned_minus_public":obs["public_aligned"]-obs["public"]}
            differences["interaction"]=differences["public_aligned_minus_public"]-differences["aligned_minus_S"]
            _,idx,n=np.unique(fams[t],return_inverse=True,return_counts=True)
            sample=np.random.default_rng(531301).integers(0,len(n),size=(2000,len(n)))
            for name,delta in differences.items():
                by=np.bincount(idx,weights=delta)
                lo,hi=np.quantile(by[sample].sum(1)/n[sample].sum(1),[.025,.975])
                rows.append([rep,target,band,name,len(delta),len(n),*np.round([delta.mean(),lo,hi],7)])
    return rows


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("prepared","private","out"):cli.add_argument(key,type=Path)
    a=cli.parse_args()
    private=a.private.resolve();out=a.out.resolve()
    if private.is_relative_to(V53.parent):raise ValueError("저장소 밖의 계산 폴더가 필요합니다")
    os.chdir(a.prepared)
    common.OUT=out;out.mkdir(parents=True,exist_ok=True)
    sources=[Path(__file__),"s_inputs.npz","entries.json","mapping.json","observations.zip",
             *[f"s_aux_{k}.npz" for k in range(5)],V53/"fingering/fit_s.py",
             V53/"fingering/select_s.py",V53/"fingering/search.py",V53/"fingering/training.py",
             V53/"deeprecovery/movement_inputs.py",V53/"tempo/fit_gauge.py",V53/"balance/fit_r.py",
             V53/"rounds/common.py",V53/"fingering/players_fit.py",V53/"research/player_check.py"]
    digest=hashlib.sha256((common.data_hash(sources)+np.__version__+scipy.__version__).encode()).hexdigest()
    ck=private/digest;ck.mkdir(exist_ok=True,parents=True)
    d=common.load();dev=d["dev"]
    if int(dev.sum())!=2027:raise ValueError("개발 분할 오류")
    d["Y"][~dev]=np.nan
    result=[];metrics=[];comparisons=[];counts=[]
    for rep in [0,1]:
        full=np.full((len(ARMS),len(dev),2),np.nan)
        for fold in range(5):
            file=ck/f"fold-{rep}-{fold}.npz"
            if not file.exists():
                test,p,fit_counts=fold_fit(d,rep,fold,ck)
                import io
                buf=io.BytesIO()
                np.savez_compressed(buf,mask=test,pred=p,counts=json.dumps(fit_counts))
                common.atomic(file,buf.getvalue())
                print("원곡군 재적합",rep,fold,flush=True)
            with np.load(file) as z:
                full[:,z["mask"]]=z["pred"];counts.extend(json.loads(str(z["counts"])))
        if np.isfinite(full[:,~dev]).any():raise ValueError("개발 외 평가값 생성")
        m={};errors={}
        for i,arm in enumerate(ARMS):
            m[arm],errors[arm]=evaluate(full[i,dev],d["Y"][dev],d["family"][dev])
            for gauge,stats in m[arm].items():
                metrics.append([rep,arm,gauge,stats["n"],stats["families"],*np.round(
                    [stats[k] for k in ("mae","median","p90","worst")],6),stats.get("strict",""),
                    stats.get("strict_eligible","")])
        comparisons.extend(contrasts(errors,d["Y"][dev],d["family"][dev],rep))
        result.append(m)
    with (V53/"fingering/results/controlled.tsv").open() as src:
        reference={r["model"]:r for r in csv.DictReader(src,delimiter="\t") if r["subset"]=="all"}
    for arm,original in [("S","S"),("public","no_aux")]:
        for g in ("easy","hard","gap"):
            if abs(result[0][arm][g]["mae"]-float(reference[original][g+"_mae"]))>5.1e-6:
                raise ValueError("기존 개발 평균오차 불일치")
            if g!="gap" and result[0][arm][g]["strict"]!=int(reference[original][g+"_strict"]):
                raise ValueError("기존 개발 엄격 일치 불일치")
    eligible=[arm for arm in ARMS[1:] if all(passed(r[arm],r["S"]) for r in result)]
    selected=min(eligible,key=lambda arm:sum(r[arm][g]["mae"] for r in result for g in ("easy","hard","gap"))) if eligible else None
    decision=dict(eligible=eligible,selected=selected,hash=digest,
                  folds_per_partition=5,partitions=2,arms=list(ARMS),development_charts=int(dev.sum()),
                  outer_targets_read_for_evaluation=0)
    common.save("metrics.tsv",["partition","recipe","gauge","charts","families","mae","median","p90","max","strict_hits","strict_eligible"],metrics)
    common.save("comparisons.tsv",["partition","gauge","reference_band","contrast","charts","families","mae_delta",
                "families_p025","families_p975"],comparisons)
    common.save("folds.tsv",["partition","fold","gauge","public_train","auxiliary_available","development_test"],counts)
    common.dump(out/"decision.json",decision)
    if selected is not None:
        _,p,_=fold_fit(d,0,-1,ck)
        with (ck/"candidate.tsv").open("w") as f:
            print("md5","candidate_easy","candidate_hard",sep="\t",file=f)
            for key,values in zip(d["md"],p[ARMS.index(selected)]):print(key,*values,sep="\t",file=f)
    print(json.dumps(decision,ensure_ascii=False))


if __name__=="__main__":main()
