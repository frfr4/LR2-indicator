"""중립 POOR로 분리한 손동작 생존 비용. S의 실제 피해 단조성을 보존한다."""
import argparse
import dataclasses
import fcntl
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from scipy.linalg import solve

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent
sys.path.insert(0,str(PARENT))
spec=importlib.util.spec_from_file_location("survival_v1",PARENT/"search.py")
previous=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=previous
spec.loader.exec_module(previous)
from baseline import identity

ROUNDS=192
WIDTH=8


@dataclasses.dataclass(frozen=True)
class Trial(previous.Trial):
    robust: float
    family_weight: float


def propose(n,history):
    rng=np.random.default_rng([531246,n])
    top=sorted(history,key=lambda q:(q["loss"],q["id"]))[:16]
    seen={Trial(**r["params"]) for r in history}; group=[]
    while len(group)<WIDTH:
        s=Trial(int(rng.integers(5)),int(rng.integers(1,8)),int(rng.integers(4)),
                int(rng.integers(4)),int(rng.integers(2)),float(rng.choice([0.,.25,.5,.75,1.])),
                float(np.round(10**rng.uniform(-1.,2.6),7)),float(np.round(10**rng.uniform(.6,4.2),7)),
                float(rng.choice([0.,.65,1.3,2.6])),float(rng.choice([0.,.5,1.])))
        if top and len(group)<WIDTH//2:
            p=Trial(**top[rng.integers(len(top))]["params"])
            values=dataclasses.asdict(p)
            for key in values:
                if key.endswith("ridge"):
                    values[key]=round(values[key]*np.exp(rng.uniform(-.7,.7)),7)
                elif rng.random()<.3:values[key]=getattr(s,key)
            if min(values["extra_ridge"],values["base_ridge"])<1.e-6:continue
            s=Trial(**values)
        if s not in seen:seen.add(s);group.append(s)
    return group


def coordinates(F,s):
    x,z=previous.columns(F,s)
    # Both removed coordinates were constant for neutral POOR: the damage and its miss budget.
    x=np.delete(x,[1,2],axis=1)
    return x,z


def design(x,z,s):
    parts=[np.ones((len(x),1)),x]
    if s.quadratic:parts.extend((x[:,1:4]**2,x[:,[2]]*x[:,7:]))
    C=np.column_stack(parts)
    terms=[z]
    # Absolute hand effort and concentration of hardest actions in the chart.
    # Neither context changes with declared TOTAL.
    if s.interact&1:terms.append(z*x[:,[2]])
    if s.interact&2:terms.append(z*(x[:,[3]]-x[:,[1]]))
    return C,np.column_stack(terms)


def fit(F,s,train,y,test,family,serialize=False):
    x,z=coordinates(F,s)
    xx,mx,sx=previous.standard(x,train);zz,mz,sz=previous.standard(z,train)
    C,E=design(xx,zz,s)
    c,e=C[train],E[train]
    target=y[train,1]-s.gap*y[train,0]
    _,inv,n=np.unique(family[train],return_inverse=True,return_counts=True)
    w=n[inv].astype(float)**-s.family_weight
    w/=w.mean()
    def nuisance(w, target):
        gram=c.T@(w[:,None]*c)
        inds=np.arange(1,len(gram))
        gram[inds,inds]+=s.base_ridge
        return solve(gram,c.T@(w[:,None]*target),assume_a="pos",check_finite=False)
    if s.robust>0.:
        initial=nuisance(w,target[:,None])[:,0]
        residual=target-c@initial
        scale=max(np.median(np.abs(residual-np.median(residual)))/.67449,1.e-6)
        w/=np.hypot(1.,residual/(scale*s.robust))
        w/=w.mean()
    base=nuisance(w,np.column_stack((target,e)))
    gram=e.T@(w[:,None]*(e-c@base[:,1:]))
    gram.flat[::len(gram)+1]+=s.extra_ridge
    beta=solve(gram,e.T@(w*(target-c@base[:,0])),assume_a="pos",check_finite=False)
    gamma=base[:,1:]@beta
    delta=E[test]@beta-C[test]@gamma
    if not np.isfinite(delta).all():raise ValueError("손동작 비용 비유한 값")
    if serialize:
        return delta,dict(params=dataclasses.asdict(s),mx=mx.tolist(),sx=sx.tolist(),mz=mz.tolist(),
                          sz=sz.tolist(),beta=beta.tolist(),gamma=gamma.tolist())
    return delta


def evaluate(study,s,r,with_predictions=False):
    p=study.p[r].copy()
    for train,test in study.masks[r]:
        p[test,1]+=fit(study.F,s,train,study.y,test,study.family)
    m=previous.stats(p[study.dev],study.y[study.dev])
    valid=study.dev & np.isfinite(study.y).all(1)
    _,group,n=np.unique(study.family[valid],return_inverse=True,return_counts=True)
    truth=np.rint(100*study.y[valid])
    def errors(arr):
        e=np.rint(arr[valid]*100)-truth
        return np.abs(np.column_stack((e[:,1],e[:,1]-e[:,0])))*.01
    diff=errors(p)-errors(study.p[r])
    for j,target in enumerate(["hard","gap"]):
        sumg=np.bincount(group,weights=diff[:,j])
        m["drop_worst_"+target]=float(np.max((sumg.sum()-sumg)/(n.sum()-n)))
    return (m,p) if with_predictions else m


def score(m,b):
    loss=previous.scores(m,b)
    return loss+.4*(m["drop_worst_hard"]+m["drop_worst_gap"])


def passed(m,b):
    return previous.gate(m,b) and m["drop_worst_hard"]<0 and m["drop_worst_gap"]<0


def run(a):
    prepared=a.prepared.resolve();first=a.scratch.resolve();private=first/"neutral"
    if first.is_relative_to(previous.V53.parent):raise ValueError("비공개 폴더 필요")
    out=a.out
    out.mkdir(exist_ok=True,parents=True)
    timeline=private/"1.tsv"
    h=hashlib.sha256(identity(prepared).encode())
    for path in [timeline,Path(__file__),HERE/"extract.cpp",PARENT/"search.py",PARENT/"survival.hpp",
                 previous.V53/"endingstudy/ending.hpp",prepared/"native_s.tsv"]:
        h.update(path.read_bytes())
    stamp=h.hexdigest()
    cache=private/"checkpoints"/stamp;cache.mkdir(parents=True,exist_ok=True)
    study=previous.Study(prepared,first,timeline)
    history=[]
    for n in range(1,ROUNDS+1):
        specs=propose(n,history)
        dst=cache/f"round-{n:04d}.json"; rows=json.loads(dst.read_text()) if dst.exists() else []
        if len(rows)>WIDTH:raise ValueError("불완전한 중단점")
        for k,s in enumerate(specs):
            params=dataclasses.asdict(s)
            if k<len(rows):
                if rows[k]["params"]!=params:raise ValueError("다른 설정의 중단점")
                continue
            m=evaluate(study,s,0)
            rows.append(dict(id=(n-1)*WIDTH+k,round=n,params=params,metrics=m,loss=score(m,study.base[0])))
            previous.write_json(dst,rows)
        history.extend(rows)
        if n%16==0:print("중립 회차",n,"최선",min(q["loss"] for q in history),flush=True)
    pkeys=list(dataclasses.asdict(specs[0]))
    mkeys=[*study.base[0],"drop_worst_hard","drop_worst_gap"]
    previous.table(out/"search.tsv.gz",["id","round",*pkeys,*mkeys,"loss"],
          [[q["id"],q["round"],*[q["params"][k] for k in pkeys],*[q["metrics"][k] for k in mkeys],
            q["loss"]] for q in history])
    finalists=sorted(history,key=lambda q:(q["loss"],q["id"]))[:24]
    confirmed=[]
    for q in finalists:
        m=evaluate(study,Trial(**q["params"]),1)
        confirmed.append((q,m,score(m,study.base[1]),passed(q["metrics"],study.base[0]) and passed(m,study.base[1])))
    previous.table(out/"confirmation.tsv",["id","partition","pass_both","loss",*mkeys],[
        [q["id"],r,valid,loss,*[values[k] for k in mkeys]] for q,m,l,valid in confirmed
        for r,values,loss in ((0,q["metrics"],q["loss"]),(1,m,l))])
    eligible=[row for row in confirmed if row[3]]
    best=min(eligible or confirmed,key=lambda row:(row[0]["loss"]+row[2],row[0]["id"]))
    q=best[0]; s=Trial(**q["params"]); train=study.dev & np.isfinite(study.y).all(1)
    all_charts=np.ones(len(train),bool)
    correction,weights=fit(study.F,s,train,study.y,all_charts,study.family,True)
    previous.write_json(private/"weights.json",weights)
    native=np.loadtxt(prepared/"native_s.tsv",usecols=(1,2))
    if not np.array_equal(study.md,np.loadtxt(prepared/"native_s.tsv",usecols=0,dtype=str)):
        raise ValueError("원본 S 차분 순서 불일치")
    native[:,1]+=correction
    destination=private/("candidate.tsv" if eligible else "native_comparison.tsv")
    previous.table(destination,["md5","candidate_easy","candidate_hard"],[
        [key,format(e,".17g"),format(h,".17g")] for key,(e,h) in zip(study.md,native)])
    decision=dict(input_sha256=stamp,rounds=ROUNDS,search_candidates=len(history),search_fits=len(history)*5,
                  repartition_candidates=len(confirmed),repartition_fits=5*len(confirmed),
                  choice=q["id"],params=q["params"],development_base=study.base,
                  development_candidate=[q["metrics"],best[1]],candidates_passing_both=len(eligible),
                  eligible_for_heldout=bool(eligible),prediction_sha256=hashlib.sha256(destination.read_bytes()).hexdigest())
    previous.write_json(out/"decision.json",decision)
    previous.write_json(private/"frozen.json",decision)
    for r in (0,1):
        _,p=evaluate(study,s,r,True)
        previous.table(private/f"oof-{r}.tsv",["md5","fold","base_easy","base_hard","candidate_easy","candidate_hard"],
             [[md,int(f),*b,*v] for md,f,b,v in zip(study.md[study.dev],study.fold[r][study.dev],study.p[r][study.dev],p[study.dev])])
    print(json.dumps(decision),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","scratch","out"):cli.add_argument(name,type=Path)
    args=cli.parse_args()
    with (args.scratch/"neutral"/"search.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);run(args)
