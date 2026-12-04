"""동일 원곡군 두 분할로 구성한 S의 개발 예측과 보조 자료만 비공개 저장한다."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import scipy

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0, str(V53 / "rounds"))
import common
from fit_s import BLEND, MODEL
from search import Spec, design, infer, learn, predict
from players_fit import joined, ability, borrowed, official_entries


def atomic_npz(path, **values):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        np.savez(f, **values)
        name=f.name
    os.replace(name, path)


def identity(prepared):
    h = hashlib.sha256()
    for path in [Path(__file__), prepared/"s_inputs.npz", prepared/"entries.json", prepared/"mapping.json",
                 prepared/"observations.zip", *[prepared/f"s_aux_{n}.npz" for n in range(5)],
                 V53/"rounds/common.py", V53/"fingering/players_fit.py", V53/"fingering/fit_s.py",
                 V53/"fingering/select_s.py", V53/"fingering/search.py", V53/"fingering/training.py",
                 V53/"tempo/fit_gauge.py", V53/"research/player_check.py", V53/"balance/fit_r.py"]:
        h.update(path.read_bytes())
    h.update((np.__version__+scipy.__version__).encode())
    return h.hexdigest()


def prepare(prepared, target):
    os.chdir(prepared)
    d=common.load()
    d["Y"][~d["dev"]]=np.nan
    u,i,v=joined(d)
    known=official_entries(Path("entries.json"))
    slope=np.array([known[k]["chartDiscrimination"] if k in known else 0. for k in d["md"]])
    target.mkdir(parents=True,exist_ok=True)
    for repeat in (0,1):
        fold=common.folds(d,repeat)
        for f in range(5):
            dst=target / f"S-{repeat}-{f}.npz"
            if dst.exists():continue
            train=d["dev"] & (fold!=f)
            test=d["dev"] & (fold==f)
            if set(d["family"][train]) & set(d["family"][test]):
                raise ValueError("곡군 중복")
            y=d["Y"].copy(); y[~train]=np.nan
            charts=len(test)
            raw=[]; prior=[]
            for j,gauge in enumerate(("easy","hard")):
                if repeat==0:
                    with np.load(prepared/f"s_aux_{f}.npz") as a: aux=a[gauge]
                else:
                    anchor=train & np.isfinite(y[:,j])
                    b=np.array([known[k]["clearDifficulty"][gauge] if anchor[n] else 0.
                                for n,k in enumerate(d["md"])])
                    passed=v>=(2+2*j)
                    strength,n=ability(u,i,passed,slope,b,anchor)
                    estimate,count,_,discrimination,info=borrowed(
                        d,u,i,passed,train & ~anchor,strength,n)
                    aux=np.c_[estimate,count,info,discrimination]
                if np.isfinite(aux[~train,0]).any(): raise ValueError("보조 입력 누출")
                for spec, part, aids in ((MODEL, raw, aux), (Spec("none"),prior,np.full((charts,4),np.nan))):
                    x,w=design(d,j,spec)
                    model=learn(x,w,d["F"][j],j,spec,d["pop"],y[:,j],train,d["m"],aids,y[:,1] if j==0 else None)
                    part.append(infer(x[test],d["F"][j,test],model,spec))
            p=.8*predict(raw,d["m"],*BLEND)+.2*predict(prior,d["m"],.65,.5,.5)
            p[d["L"][test,34]<50,0]=-1.
            atomic_npz(dst,test=test,p=p)
            print("S 원곡군 재적합",repeat,f,flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prepared",type=Path)
    cli.add_argument("scratch",type=Path)
    args=cli.parse_args()
    prepared=args.prepared.resolve(); scratch=args.scratch.resolve()
    if scratch.is_relative_to(V53.parent): cli.error("저장소 밖의 비공개 scratch 필요")
    prepare(prepared,scratch/"S"/identity(prepared))
