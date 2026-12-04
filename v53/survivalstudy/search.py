"""원곡군 5분할에서 시간순 손동작이 설명하는 HARD 추가 비용을 연속 적합한다."""
import argparse
import csv
import fcntl
import gzip
import hashlib
import io
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from scipy.linalg import solve

from baseline import HERE, V53, common, identity

WIDTH = 8
ROUNDS = 160


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(content)
        tmp = f.name
    os.replace(tmp, path)


def write_json(path, data):
    atomic(path, (json.dumps(data, indent=2, sort_keys=True, allow_nan=False)+"\n").encode())


def table(path, header, rows):
    b = io.StringIO()
    csv.writer(b, delimiter="\t", lineterminator="\n").writerows([header, *rows])
    content = b.getvalue().encode()
    atomic(path, gzip.compress(content,mtime=0) if path.suffix == ".gz" else content)


@dataclass(frozen=True)
class Trial:
    # Family of physical evidence, player margin scenarios, layout statistic and loss context.
    view: int
    scales: int
    spread: int
    interact: int
    quadratic: int
    gap: float
    base_ridge: float
    extra_ridge: float


def schedules(round_id, history):
    rng = np.random.default_rng([531231,round_id])
    elite = sorted(history, key=lambda t:(t["loss"],t["id"]))[:16]
    seen = {Trial(**t["params"]) for t in history}
    candidates = []
    while len(candidates) < WIDTH:
        spec = Trial(*map(int,[rng.integers(5),rng.integers(1,8),rng.integers(4),
                              rng.integers(4),rng.integers(2)]),
                     float(rng.choice([0.,.25,.5,.75,1.])), round(float(10**rng.uniform(-1.,2.3)),6),
                     round(float(10**rng.uniform(.6,3.8)),6))
        if elite and len(candidates) < WIDTH//2:
            parent = Trial(**elite[rng.integers(len(elite))]["params"])
            choices = asdict(parent)
            for name in ("view","scales","spread","interact","quadratic","gap"):
                if rng.random()<.25: choices[name]=getattr(spec,name)
            for name in ("base_ridge","extra_ridge"):
                choices[name]=round(getattr(parent,name)*np.exp(rng.uniform(-.8,.8)),7)
            if min(choices["base_ridge"],choices["extra_ridge"]) < 1.e-6:continue
            spec=Trial(**choices)
        if spec not in seen:
            seen.add(spec); candidates.append(spec)
    return candidates


def columns(data, spec):
    common_values, margins = data
    available = [k for k in range(3) if spec.scales & (1<<k)]
    # 열은 시간순 대 균등 분포의 최저점 차이, 전반 최저점, 저체력 비율,
    # 회복한 피해, 저체력 완화로 피한 추가 피해와 저체력 시간 변화다.
    subset = [(0,1),(0,2,3),(0,4,5),(1,2,3,4),(0,1,2,3,4,5)][spec.view]
    use = [(0,), (0,1), (0,2), (0,1,2)][spec.spread]
    parts = [margins[k][:,available,:][:,:,subset].reshape(len(common_values),-1) for k in use]
    return common_values, np.column_stack(parts)


def physical(path, ids):
    with path.open() as f:
        names=[]; numbers=[]
        for row in f:
            key,values=row.split("\t",1)
            names.append(key);numbers.append(np.fromstring(values,sep="\t"))
    x=np.asarray(numbers).reshape(len(names),6,2,30)
    if names!=list(ids) or not np.isfinite(x).all():raise ValueError("입력 차분 불일치")
    values=x[:,:,:,6:].reshape(len(x),6,2,3,8)
    # Remove time order from the comparison model, retaining total miss expectation,
    # damage per POOR, miss budget, number of notes, average & peak hand demands.
    global_base=np.log1p(x[:,0,0,:3])
    effort=np.log1p(x[:,:,:,3:6])
    flat=np.log1p(values[...,:2])
    base=np.column_stack([global_base,effort.mean((1,2)),effort.std(1).mean(1),
                          flat.mean((1,2)).reshape(len(x),-1)])
    margins=np.stack([values[...,2]-values[...,1],values[...,3],100*values[...,4],values[...,5],
                      values[...,6]-values[...,2],100*(values[...,7]-values[...,4])],axis=-1)
    # A signed coordinate for the distribution of errors; absolute star estimates remain unbounded.
    margins=np.arcsinh(margins)
    return base,(margins.mean((1,2)),margins.std(1).mean(1),margins[:,:,0].mean(1)-margins[:,:,1].mean(1))


def standard(x, fit):
    m=x[fit].mean(0)
    s=x[fit].std(0)
    s=np.where(s>1.e-8,s,1.)
    return (x-m)/s,m,s


def design(x,z,spec):
    common_cols=[np.ones((len(x),1)),x]
    if spec.quadratic:
        common_cols.extend((x[:,3:6]**2,x[:,[4]]*x[:,9:]))
    C=np.column_stack(common_cols)
    blocks=[z]
    if spec.interact & 1:blocks.append(z*x[:,[4]])
    if spec.interact & 2:blocks.append(z*x[:,[1]])
    return C,np.column_stack(blocks)


def fit(data,spec,train,y,predict,export=False):
    x,z=columns(data,spec)
    xx,mx,sx=standard(x,train);zz,mz,sz=standard(z,train)
    C,E=design(xx,zz,spec)
    c,e=C[train],E[train]
    target=y[train,1]-spec.gap*y[train,0]
    gram=c.T@c
    diag=np.arange(len(gram))
    gram[diag[1:],diag[1:]]+=spec.base_ridge
    cross=c.T@e
    nuisance=solve(gram,np.column_stack((c.T@target,cross)),assume_a="pos",
                   check_finite=False)
    # Schur complement of a joint ridge fit. Same labels, anchors, base and penalty in
    # both fits. Only the incremental prediction supplied by chronology enters S.
    g=e.T@e-cross.T@nuisance[:,1:]
    g.flat[::len(g)+1]+=spec.extra_ridge
    beta=solve(g, e.T@(target-c@nuisance[:,0]),assume_a="pos",check_finite=False)
    gamma=nuisance[:,1:]@beta
    delta=E[predict]@beta-C[predict]@gamma
    if not np.isfinite(delta).all():raise ValueError("비유한 추정")
    if export:
        return delta,dict(mx=mx.tolist(),sx=sx.tolist(),mz=mz.tolist(),sz=sz.tolist(),
                          beta=beta.tolist(),gamma=gamma.tolist(),params=asdict(spec))
    return delta


def stats(guess,y):
    ge=np.rint(guess*100); ref=np.rint(y*100)
    both=np.isfinite(ref).all(1)
    h=(ge[both,1]-ref[both,1])*.01
    gap=h-(ge[both,0]-ref[both,0])*.01
    hard=ref[both,1]*.01
    n=int(np.count_nonzero((abs(h)<np.where(hard<25,.30,.20)) & (hard<=28)))
    return dict(hard=float(abs(h).mean()),gap=float(abs(gap).mean()),median=float(np.median(abs(h))),
                p90=float(np.quantile(abs(h),.9)),worst=float(abs(h).max()),hits=n,
                inversions=int(np.count_nonzero(ge[:,0]>ge[:,1])))


class Study:
    def __init__(self,prepared,private,timeline):
        with np.load(prepared/"s_inputs.npz") as d:
            self.dev=d["dev"]
            self.md=d["md"]
            self.y=d["Y"].copy()
            self.y[~self.dev]=np.nan
            self.family=d["family"]
            self.fold=[common.folds(d,r) for r in (0,1)]
        self.F=physical(timeline,self.md)
        self.p=[]
        stamp=identity(prepared)
        self.masks=[]
        for r,fold in enumerate(self.fold):
            p=np.full_like(self.y,np.nan)
            groups=[]
            for f in range(5):
                with np.load(private/"S"/stamp/f"S-{r}-{f}.npz") as a:
                    mask=self.dev & (fold==f)
                    if not np.array_equal(mask,a["test"]):raise ValueError("분할 지문 불일치")
                    p[mask]=a["p"]
                train=self.dev & (fold!=f) & np.isfinite(self.y).all(1)
                if set(self.family[train]) & set(self.family[mask]):raise ValueError("곡군 중복")
                groups.append((train,mask))
            self.p.append(p)
            self.masks.append(groups)
        self.base=[stats(p[self.dev],self.y[self.dev]) for p in self.p]
        with (V53/"fingering/results/controlled.tsv").open() as file:
            archived=next(q for q in csv.DictReader(file,delimiter="\t") if q["model"]=="S" and q["subset"]=="all")
        for key, ref in [("hard","hard_mae"),("gap","gap_mae")]:
            if abs(self.base[0][key]-float(archived[ref]))>.000006:raise ValueError("S 재현 불일치")

    def trial(self,spec,r,with_predictions=False):
        p=self.p[r].copy()
        for train,test in self.masks[r]:
            p[test,1]+=fit(self.F,spec,train,self.y,test)
        m=stats(p[self.dev],self.y[self.dev])
        return (m,p) if with_predictions else m


def scores(m,b):
    return (m["hard"]-b["hard"])+.75*(m["gap"]-b["gap"])+.1*(m["p90"]-b["p90"])


def gate(m,b):
    return m["hard"]<b["hard"] and m["gap"]<b["gap"] and m["hits"]>=b["hits"]


def study(args):
    prepared=args.prepared.resolve()
    private=args.private.resolve()
    public=args.out.resolve()
    if private.is_relative_to(V53.parent):raise ValueError("저장소 밖 개인 작업 폴더 필요")
    public.mkdir(parents=True,exist_ok=True)
    timeline=private/"timeline.tsv"
    h=hashlib.sha256(identity(prepared).encode())
    for p in [timeline,Path(__file__),HERE/"replay.cpp",HERE/"survival.hpp",V53/"endingstudy/ending.hpp",
              V53/"fingering/hands_s.hpp",prepared/"native_s.tsv"]:
        h.update(p.read_bytes())
    stamp=h.hexdigest()
    checkpoint=private/"checkpoints"/stamp
    checkpoint.mkdir(parents=True,exist_ok=True)
    study=Study(prepared,private,timeline)
    history=[]
    for n in range(1,ROUNDS+1):
        group=schedules(n,history)
        cache=checkpoint/f"round-{n:04d}.json"
        results=json.loads(cache.read_text()) if cache.exists() else []
        if len(results)>WIDTH:raise ValueError("중단점 설정 수 초과")
        for k,spec in enumerate(group):
            if k<len(results):
                if results[k]["params"]!=asdict(spec):raise ValueError("중단점 후보 불일치")
                continue
            metrics=study.trial(spec,0)
            results.append(dict(id=(n-1)*WIDTH+k,round=n,params=asdict(spec),metrics=metrics,
                                loss=scores(metrics,study.base[0])))
            write_json(cache,results)
        history+=results
        if n%10==0:print("회차",n,"최선",min(q["loss"] for q in history),flush=True)
    ordered=sorted(history,key=lambda q:(q["loss"],q["id"]))
    table(public/"search.tsv.gz",["id","round",*asdict(group[0]),*study.base[0],"loss"],
          [[q["id"],q["round"],*[q["params"][k] for k in asdict(group[0])],
            *[q["metrics"][k] for k in study.base[0]],q["loss"]] for q in history])
    confirmed=[]
    for q in ordered[:24]:
        m=study.trial(Trial(**q["params"]),1)
        confirmed.append((q,m,scores(m,study.base[1]),gate(q["metrics"],study.base[0]) and gate(m,study.base[1])))
    table(public/"confirmation.tsv",["id","partition","gate","loss",*study.base[0]],[
        [q["id"],r,passed,loss,*[m[k] for k in study.base[r]]]
        for q,b,l,passed in confirmed for r,loss,m in [(0,q["loss"],q["metrics"]),(1,l,b)]])
    eligible=[c for c in confirmed if c[3]]
    best=min(eligible or confirmed,key=lambda c:(c[0]["loss"]+c[2],c[0]["id"]))
    choice=best[0]
    spec=Trial(**choice["params"])
    train=study.dev & np.isfinite(study.y).all(1)
    delta,model=fit(study.F,spec,train,study.y,np.ones(len(train),bool),True)
    # Only the frozen selection reaches full input inference; no held-out target is loaded here.
    native=np.loadtxt(prepared/"native_s.tsv",usecols=(1,2))
    if not np.array_equal(study.md,np.loadtxt(prepared/"native_s.tsv",usecols=0,dtype=str)):
        raise ValueError("native MD5 불일치")
    native[:,1]+=delta
    decision=dict(input_sha256=stamp,rounds=ROUNDS,search_candidates=len(history),
                  search_fits=len(history)*5,repartition_candidates=len(confirmed),
                  repartition_fits=len(confirmed)*5,development_base=study.base,
                  choice=choice["id"],params=asdict(spec),development_candidate=[choice["metrics"],best[1]],
                  candidates_passing_both=len(eligible),eligible_for_heldout=bool(eligible))
    write_json(public/"decision.json",decision)
    write_json(private/"weights.json",model)
    if eligible:
        table(private/"candidate.tsv",["md5","candidate_easy","candidate_hard"],
              [[k,format(e,".17g"),format(h,".17g")] for k,(e,h) in zip(study.md,native)])
        decision["prediction_sha256"]=hashlib.sha256((private/"candidate.tsv").read_bytes()).hexdigest()
    write_json(private/"frozen.json",decision)
    for r in (0,1):
        _,p=study.trial(spec,r,True)
        table(private/f"oof-{r}.tsv",["md5","fold","base_easy","base_hard","candidate_easy","candidate_hard"],
              [[k,int(f),*b,*v] for k,f,b,v in zip(study.md[study.dev],study.fold[r][study.dev],
               study.p[r][study.dev],p[study.dev])])
    print(json.dumps(decision,ensure_ascii=False),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","private","out"):cli.add_argument(name,type=Path)
    args=cli.parse_args()
    args.private.mkdir(exist_ok=True,parents=True)
    with (args.private/"search.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        study(args)
