"""두 선수 집단을 교차해 기록에서 학습한 개인차와 숨긴 별 난도를 검증한다."""
import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np
import scipy
from scipy import sparse
from scipy.special import expit
from sklearn.utils.extmath import randomized_svd
import sklearn

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'learningcurve'))
import run as curve
from training import stars

MODELS=('scalar','profiles','shuffled')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w') as f:
        json.dump(data,f,sort_keys=True,indent=2,allow_nan=False)
        f.write('\n')
    Path(f.name).replace(path)


def profiles(u,i,y,theta,counts,slope,difficulty,train,donors):
    tr=train[i] & (counts[u]>=8)
    users,cols=u[tr],i[tr]
    values=y[tr]-expit(slope[cols]*(theta[users]-difficulty[cols]))
    rows=donors[users]
    ncol=np.bincount(cols[rows],minlength=len(train))
    avg=np.bincount(cols[rows],weights=values[rows],minlength=len(train))/np.maximum(ncol,1)
    values=values-avg[cols]
    # An item with more observed responses has greater precision; dependence on
    # popularity is reduced through its donor-only residual column norm.
    norm=np.sqrt(np.bincount(cols[rows],weights=values[rows]**2,minlength=len(train))+1.)
    mat=sparse.csr_matrix((values/norm[cols],(users,cols)),shape=(len(theta),len(train)))
    mat=mat.multiply((1/np.sqrt(np.maximum(counts,1)))[:,None]).tocsr()
    active=donors & (counts>=8)
    _,_,axes=randomized_svd(mat[active],n_components=2,n_iter=5,random_state=61204)
    z=mat @ axes.T
    control=np.column_stack([np.ones(len(theta)),theta,theta**2,np.log1p(counts)])
    nuisance=np.linalg.lstsq(control[active],z[active],rcond=None)[0]
    z=z-control @ nuisance
    scale=z[active].std(0)
    if not np.all(scale>0):
        raise ValueError("잠재 좌표 분산 소실")
    return z/scale


def placebo(z,theta,counts,donors):
    groups=(counts>=8)
    skill_bin=np.searchsorted(np.quantile(theta[groups & donors],np.arange(1,12)/12),theta)
    count_bin=np.searchsorted(np.quantile(counts[groups & donors],(.25,.5,.75)),counts)
    bins=(skill_bin*4+count_bin)*2+donors
    out=z.copy()
    rng=np.random.default_rng(61204)
    for g in np.unique(bins[groups]):
        ids=np.flatnonzero(groups & (bins==g))
        out[ids]=z[rng.permutation(ids)]
    return out


def estimate(x,y):
    # Coordinates are centered at the donor mean general skill. The public
    # 50% location is later evaluated at zero profile, keeping its sign free.
    penalty=np.array([.15,4.]+[4.]*(x.shape[1]-2))
    prior=np.zeros(x.shape[1]); prior[1]=3.
    beta=prior.copy()
    beta[0]=np.log((y.sum()+1.)/(len(y)-y.sum()+1.))
    for iteration in range(60):
        eta=x @ beta
        p=expit(eta)
        grad=x.T @ (y-p)-penalty*(beta-prior)
        gram=x.T @ ((p*(1-p))[:,None]*x)+np.diag(penalty)
        step=np.linalg.solve(gram,grad)
        if np.max(np.abs(step))<1e-7:
            return beta
        old=np.logaddexp(0.,(1-2.*y)*eta).sum()+.5*np.sum(penalty*(beta-prior)**2)
        factor=1.
        for k in range(25):
            guess=beta+factor*step
            nxt=np.logaddexp(0.,(1-2.*y)*(x @ guess)).sum()+.5*np.sum(penalty*(guess-prior)**2)
            if nxt<=old+1e-10:
                break
            factor*=.5
        else:
            raise RuntimeError('차분별 로지스틱 수렴 실패')
        beta=guess
    raise RuntimeError('차분별 로지스틱 반복 초과')


def one_chart(users,outcomes,theta,z,shuffled,donors,m):
    a=donors[users]
    y=outcomes[a].astype(float)
    n=int(y.sum())
    if len(y)<60 or min(n,len(y)-n)<6 or a.all():
        return None
    level=theta[users]
    center=float(level[a].mean())
    base=np.column_stack((np.ones(len(users)),level-center))
    matrices=[base,np.column_stack((base,z[users])),np.column_stack((base,shuffled[users]))]
    results=[]
    for x in matrices:
        b=estimate(x[a],y)
        eta=x[~a] @ b
        test=outcomes[~a]
        error=expit(eta)-test
        d=float(stars(np.array([center-b[0]/b[1]]),m)[0]) if b[1]>1. else None
        results.append(dict(star=d,sse=float(error @ error),logloss=float(np.logaddexp(0.,(1-2.*test)*eta).sum())))
    return dict(n=int((~a).sum()),estimates=results)


def compute(prepared,cache):
    os.chdir(prepared)
    with np.load('s_inputs.npz',allow_pickle=False) as f:
        keep=f['dev'] & (f['fold']!=4)
        d={k:f[k][keep] for k in ('md','Y','family','fold')}
        m=f['m']
    assert len(d['md'])==1640
    u,i,lamp=curve.joined(d)
    refs=curve.official_entries(Path('entries.json'))
    sizes=np.bincount(i,minlength=len(d['md']))
    ordered=np.argsort(i,kind='stable')
    offsets=np.r_[0,np.cumsum(sizes)]
    out=[]
    for gauge,name in enumerate(('easy','hard')):
        y_all=lamp>=2+2*gauge
        known=np.isfinite(d['Y'][:,gauge])
        for fold in range(4):
            dest=cache/f'{name}-{fold}.json'
            if not dest.exists():
                tr=known & (d['fold']!=fold)
                va=known & (d['fold']==fold)
                assert not set(d['family'][tr]) & set(d['family'][va])
                slope=np.zeros(len(tr)); difficulty=np.zeros(len(tr))
                for k in np.flatnonzero(tr):
                    item=refs[d['md'][k]]
                    slope[k]=item['chartDiscrimination']
                    difficulty[k]=item['clearDifficulty'][name]
                theta,counts=curve.ability(u,i,y_all,slope,difficulty,tr)
                panels=np.random.default_rng(61204).integers(0,2,len(theta))
                stage=[]
                for panel in range(2):
                    donors=panels==panel
                    z=profiles(u,i,y_all,theta,counts,slope,difficulty,tr,donors)
                    shuffled=placebo(z,theta,counts,donors)
                    for k in np.flatnonzero(va):
                        idx=ordered[offsets[k]:offsets[k+1]]
                        idx=idx[counts[u[idx]]>=8]
                        v=one_chart(u[idx],y_all[idx],theta,z,shuffled,donors,m)
                        if v is not None:
                            v.update(family=str(d['family'][k]),md=str(d['md'][k]),lamp=name,panel=panel,
                                     truth=float(d['Y'][k,gauge]))
                            stage.append(v)
                atomic(dest,stage)
            out.extend(json.loads(dest.read_text()))
            print(name,fold,flush=True)
    return out


def summary(rows):
    report={}
    for name in ('easy','hard'):
        for panel in range(2):
            part=[r for r in rows if r['lamp']==name and r['panel']==panel]
            rated=[r for r in part if all(v['star'] is not None for v in r['estimates'])]
            n=sum(r['n'] for r in part)
            labels=np.array([r['truth'] for r in rated])
            results={}
            for j,label in enumerate(MODELS):
                estimates=np.array([r['estimates'][j]['star'] for r in rated])
                err=np.abs(np.rint(100*estimates)-np.rint(100*labels))/100
                sse=np.array([r['estimates'][j]['sse'] for r in part])
                results[label]=dict(brier=float(sse.sum()/n),
                    chart_brier=float(np.mean(sse/[r['n'] for r in part])),
                    logloss=sum(r['estimates'][j]['logloss'] for r in part)/n,
                    mae=float(err.mean()),p90=float(np.quantile(err,.9)),median=float(np.median(err)),
                    strict=int(((labels<=28)&(err<np.where(labels<25,.30,.20))).sum()))
            report[f'{name}-{panel}']=dict(charts=len(part),star_charts=len(rated),observations=n,
                families=len({r['family'] for r in part}),models=results)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prepared',type=Path); p.add_argument('private',type=Path)
    args=p.parse_args()
    prep=args.prepared.resolve(); private=args.private.resolve()
    if private.is_relative_to(HERE.parents[1]): raise ValueError('비공개 결과 경로가 필요합니다.')
    inputs={v:digest(prep/v) for v in ('entries.json','observations.zip','s_inputs.npz')}
    deps=[Path(__file__),HERE/'protocol.md',HERE.parent/'fingering/players_fit.py',HERE.parent/'learningcurve/run.py']
    identity=dict(inputs=inputs,code={p.name:digest(p) for p in deps},numpy=np.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__)
    stamp=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    stage=private/stamp;stage.mkdir(exist_ok=True,parents=True)
    lock=(stage/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    atomic(stage/'identity.json',identity)
    reports=summary(compute(prep,stage))
    proceed=all(row['models']['profiles'][metric]<row['models'][other][metric]
                for row in reports.values() for other in ('scalar','shuffled') for metric in ('brier','mae'))
    atomic(stage/'result.json',dict(signature=stamp,report=reports,auxiliary_gate=proceed))
    print(stage,proceed,flush=True)


if __name__=='__main__':
    os.umask(0o077)
    main()
