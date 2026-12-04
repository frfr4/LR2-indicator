"""원곡군 재표집과 공식 난도 구간별 대조. 차분별 역추정값은 공개하지 않는다."""
from pathlib import Path
import argparse
import json
import numpy as np

from study import atomic, MODELS

REGIONS=(('all',-np.inf,np.inf),('under25',-np.inf,25.),('25to28',25.,28.00001),('above28',28.00001,np.inf))


def interval(values, denom, family, seed):
    _,ids=np.unique(family,return_inverse=True)
    sums=np.bincount(ids,weights=values)
    count=np.bincount(ids,weights=denom)
    if len(count)<2: return None
    rng=np.random.default_rng(seed)
    reps=[]
    for _ in range(50):
        draw=rng.integers(len(count),size=(100,len(count)))
        reps.extend(sums[draw].sum(1)/count[draw].sum(1))
    return np.quantile(reps,[.025,.975]).tolist()


def run(work):
    data=[]
    for lamp in ('easy','hard'):
        for fold in range(4):
            data.extend(json.loads((work/f'{lamp}-{fold}.json').read_text()))
    output={}
    for lamp in ('easy','hard'):
        for panel in range(2):
            group=[r for r in data if r['lamp']==lamp and r['panel']==panel]
            test=np.array([r['n'] for r in group]); fam=[r['family'] for r in group]
            delta=np.array([r['estimates'][1]['sse']-r['estimates'][0]['sse'] for r in group])
            probability=dict(delta=float(delta.sum()/test.sum()), family_95=interval(delta,test,fam,61204))
            bins={}
            rated=[r for r in group if all(m['star'] is not None for m in r['estimates'])]
            for group_name,lo,hi in REGIONS:
                part=[r for r in rated if lo<=r['truth']<hi]
                if not part:
                    bins[group_name]=dict(n=0)
                    continue
                y=np.rint(100*np.array([r['truth'] for r in part]))
                p=np.rint(100*np.array([[m['star'] for m in r['estimates']] for r in part]))
                err=np.abs(p-y[:,None])/100
                diff=err[:,1]-err[:,0]
                best=(np.abs(p-y[:,None])<np.where(y[:,None]<2500,30,20)) & (y[:,None]<=2800)
                bins[group_name]=dict(n=len(part),strict_eligible=int(sum(y<=2800)),
                    delta_mae=float(np.mean(diff)),family_95=interval(diff,np.ones(len(part)),[r['family'] for r in part],61204),
                    strict=dict(zip(MODELS,map(int,best.sum(0)))),mae=dict(zip(MODELS,err.mean(0))))
            output[f'{lamp}-{panel}']=dict(brier=probability,bands=bins)
    atomic(work/'contrasts.json',output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir',type=Path)
    run(parser.parse_args().run_dir)
