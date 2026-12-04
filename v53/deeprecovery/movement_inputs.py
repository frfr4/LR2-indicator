"""개발 원곡군만 사용하는 손·기기별 회복 추정량과 고정 S 대조군."""
from dataclasses import replace
from pathlib import Path
import hashlib
import json
import sys

import numpy as np
from scipy.spatial.distance import cdist

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0,str(V53/'endingstudy'))
from study import BLEND, MODEL, common, design, infer, learn, predict, Spec
from recovery_cv import easy_part
from training import stars, latent
from players_fit import joined, ability, borrowed, official_entries


def data():
    d=common.load()
    dev=d['dev']
    assert len(dev)==2835 and int(dev.sum())==2027
    assert not set(d['family'][dev]) & set(d['family'][~dev])
    d['Y'][~dev]=np.nan
    return d


def features(d,path):
    assert np.array_equal(d['md'],np.loadtxt(path,usecols=0,dtype=str))
    v=np.loadtxt(path,usecols=range(1,109)).reshape(-1,6,2,3,3)
    assert np.isfinite(v).all() and (v>0).all()
    neutral=[]
    costs=[]
    for p in range(3):
        flat,clock,real=np.moveaxis(v[:,:,:,p,:],-1,0)
        mean=clock.mean(axis=1)
        neutral.append(np.column_stack((np.log1p(flat.mean(axis=1)),np.log(mean/flat.mean(axis=1)),
                            clock.std(axis=1)/(1+mean),np.log(clock.max(axis=1)/clock.min(axis=1)))))
        # Every statistic is nonincreasing in actual TOTAL. Layout selection
        # is performed within a chart, with a fixed device and statistic.
        costs.append(np.column_stack([np.log(real.mean((1,2))/clock.mean((1,2))),
                          np.log(real.mean(axis=1)/mean),
                          np.log(real.max(axis=1)/clock.max(axis=1)),
                          np.log(real.min(axis=1)/clock.min(axis=1))]))
    return np.column_stack(neutral),np.column_stack(costs)


def full_design(d,neutral,costs,q):
    z,w=design(d,0,MODEL)
    spec=replace(MODEL,ridge=q['ridge'],aux=q['aux'])
    extra_weight=np.repeat(q['action'],8)/np.sqrt(8.)
    # The signed cost is scaled before the same non-negative price and
    # asinh gap solve used by S. Original EASY gauge costs remain available.
    extra_cost=costs*np.repeat(q['price'],7)
    return np.column_stack((z,neutral)),np.r_[w,extra_weight],np.c_[d['F'][0],extra_cost],spec


def actual_s(d):
    path='native_s.tsv'
    assert np.array_equal(np.loadtxt(path,usecols=0,dtype=str),d['md'])
    return np.loadtxt(path,usecols=(1,2))


def save_npz(path,**arrays):
    tmp=path.with_suffix('.part')
    with tmp.open('wb') as file:
        np.savez(file,**arrays)
    tmp.replace(path)


def ensure_aux(d,g,rep,fold,root):
    if rep==0 or fold<0:
        return Path(f's_aux_{fold}.npz')
    path=root/f'aux_{rep}_{fold}.npz'
    if path.exists(): return path
    refs=official_entries(Path('entries.json'))
    discr=np.array([refs[k]['chartDiscrimination'] if k in refs else 0. for k in d['md']])
    u,idx,level=joined(d)
    use=d['dev'] & (g!=fold)
    result={}
    for j,name in enumerate(('easy','hard')):
        anchors=use&np.isfinite(d['Y'][:,j])
        b=np.array([refs[k]['clearDifficulty'][name] if anchors[i] else 0. for i,k in enumerate(d['md'])])
        strength,num=ability(u,idx,level>=2+2*j,discr,b,anchors)
        y,support,_,slope,info=borrowed(d,u,idx,level>=2+2*j,use&~anchors,strength,num)
        assert not np.isfinite(y[~use]).any()
        result[name]=np.c_[y,support,info,slope]
    save_npz(path,**result)
    return path


def base_fold(d,rep,k,root):
    g=common.folds(d,rep)
    train=d['dev']&(g!=k)
    test=d['dev']&(g==k) if k>=0 else np.ones(len(g),bool)
    if k>=0:
        assert not set(d['family'][train])&set(d['family'][test])
    auxpath=ensure_aux(d,g,rep,k,root)
    target=root/f'base_{rep}_{k}.npz'
    if not target.exists():
        spec_r=Spec('none')
        during=[]
        with np.load(auxpath) as aux:
            for spec in (MODEL,spec_r):
                raw=[]
                for j,name in enumerate(('easy','hard')):
                    z,w=design(d,j,spec)
                    model=learn(z,w,d['F'][j],j,spec,d['pop'],d['Y'][:,j],train,
                                d['m'],aux[name],d['Y'][:,1] if not j else None)
                    raw.append(infer(z[test],d['F'][j,test],model,spec))
                if spec==MODEL: part=easy_part(raw[0],d['m'])
                during.append(predict(raw,d['m'],*(BLEND if spec==MODEL else (.65,.5,.5))))
        baseline=.8*during[0]+.2*during[1] if k>=0 else actual_s(d)
        save_npz(target,baseline=baseline,part=part)
    with np.load(target) as a:
        return train,test,auxpath,a['baseline'],a['part']


def stats(pred,truth):
    cents=np.rint(100*pred)-np.rint(100*truth)
    a=np.abs(cents[:,0]); ok=np.isfinite(a)
    g=np.abs(cents[:,1]-cents[:,0]); gap=np.nanmean(g)/100.
    easy=a[ok]/100.
    limit=np.where(truth[ok,0]<25,30,20)
    eligible=truth[ok,0]<=28
    hits=int(((a[ok]<limit)&eligible).sum())
    mae=easy.mean(); p90=np.quantile(easy,.90)
    loss=mae+.5*gap+.2*p90+.2*(1.-hits/eligible.sum())
    return np.array([loss,mae,gap,hits,p90,np.median(easy),easy.max()])

FIELDS=['loss','easy_mae','gap_mae','strict','p90','median','worst']
