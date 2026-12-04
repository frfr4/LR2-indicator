"""원곡군별 교차 눈금과 하나의 TECH 동작 가격을 적합하고 동결한다."""
import argparse
from collections import Counter
import csv
import fcntl
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

HERE=Path(__file__).resolve().parent
SCALE=38.


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(path,data):
    tmp=path.with_suffix('.partial')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    tmp.replace(path)


def weights(family):
    count=Counter(family)
    return np.asarray([1./count[f] for f in family])


def fit_scale(hard,score,family):
    design=np.column_stack((np.ones(len(hard)),hard))
    group=weights(family)
    wt=group.copy()
    previous=None
    for _ in range(500):
        root=np.sqrt(wt)
        coeff,_,rank,_=np.linalg.lstsq(root[:,None]*design,root*score,rcond=None)
        if rank!=2: raise ValueError('눈금 기울기 식별 불가')
        if previous is not None and np.max(abs(previous-coeff))<1e-12:
            return coeff
        previous=coeff
        wt=group/np.hypot(1.,(design@coeff-score)/SCALE)
    raise ArithmeticError('절대 눈금이 수렴하지 않음')


def price(work,residual,family):
    if not np.any(work>0.):
        return 0.,'positive_work_absent' if len(work) else 'no_eligible_family'
    group=weights(family)
    def slope(p):
        error=p*work-residual
        return float(np.sum(group*work*(error/np.hypot(1.,error/SCALE))))
    if slope(0.)>=0.: return 0.,'nonnegative_boundary'
    # At or above every individual optimum the convex derivative is nonnegative.
    pos=work>0.
    upper=float(np.max(residual[pos]/work[pos]))
    return float(brentq(slope,0.,np.nextafter(upper+1.,np.inf))),'interior'


def load_development(where):
    with (where/'features.tsv').open() as f:
        work={r['md5']:float(r['work']) for r in csv.DictReader(f,delimiter='\t')}
    with (where/'splits.tsv').open() as f:
        safe=[r for r in csv.DictReader(f,delimiter='\t') if r['train']=='1']
    assert all(r['blocked']=='0' and r['blind30_family']=='0' for r in safe)
    md=np.array([r['md5'] for r in safe])
    fam=np.array([r['family'] for r in safe])
    folds=np.array([int(r['fold']) for r in safe])
    weak=np.array([r['weak_tech']=='1' for r in safe])
    hard=np.array([float(r['abs_target_hard']) for r in safe])
    scores=np.array([[float(r[f's{j}']) for j in range(8)] for r in safe])
    feature=np.array([work[k] for k in md])
    return md,fam,folds,weak,hard,scores,feature


def train(where):
    md,fam,folds,weak,hard,base,work=load_development(where)
    digests={p.name:sha(p) for p in (where/'splits.tsv',where/'features.tsv',HERE/'fit.py',HERE/'splits.py',HERE/'protocol.md',HERE/'measure.hpp')}
    key=hashlib.sha256(json.dumps(digests,sort_keys=True).encode()).hexdigest()
    store=where/'fits'/key
    store.mkdir(parents=True,exist_ok=True)
    models={}
    computed=0
    for fold in range(6):
        tag=str(fold) if fold<5 else 'final'
        ckpt=store/(tag+'.json')
        if ckpt.is_file():
            models[tag]=json.loads(ckpt.read_bytes())
            continue
        select=(folds!=fold) if fold<5 else np.ones(len(md),bool)
        assert fold==5 or not (set(fam[select])&set(fam[~select]))
        scale=select&(hard>=3.)&(hard<=26.)
        coef=fit_scale(hard[scale],base[scale].max(1),fam[scale])
        eligible=select&weak
        y=coef[0]+coef[1]*hard[eligible]
        p,reason=price(work[eligible],y-base[eligible,1],fam[eligible])
        row=dict(scale=coef.tolist(),n_scale=int(scale.sum()),fit_charts=int(eligible.sum()),
                 fit_families=len(set(fam[eligible])),positive_work=int(np.sum(work[eligible]>0.)),
                 fit_md5=md[eligible].tolist(),price=p,price_status=reason)
        save(ckpt,row)
        models[tag]=row
        computed+=1
    frozen=dict(input_sha256=digests,run_digest=key,configurations=1,models=models)
    save(where/'frozen.json',frozen)
    print('동결',key,'새로 계산한 분할',computed,'전체 가격',models['final']['price'],models['final']['price_status'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_run',type=Path)
    a=p.parse_args()
    with (a.private_run/'fit.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        train(a.private_run)
