"""실제 원곡군과 합성에서 새 계수를 적합하고 중단 지점부터 다시 실행한다."""
import argparse
from collections import Counter,defaultdict
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import csv
import fcntl
import numpy as np
from scipy.optimize import minimize
from extract import AXES,HERE,rows,sha,write
from synthetic import PAIRS

GRID=list(product((.03,.1,.3,1.,3.),(.04,.16,.64,2.56),(.001,.01,.1)))
def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()
def make_real(root,role,md,pos,axis):
    meta=rows(root/role/'charts.tsv')
    labels=defaultdict(lambda:defaultdict(set))
    for r in rows(root/role/'labels.tsv'):
        if r['axis'] in AXES:labels[r['md5']][r['evidence']].add(r['axis'])
    rivals=np.sort(np.delete(axis,3,axis=1),axis=1)
    data=[]
    for r in meta:
        k=r['md5'];i=pos[k]
        if r['role']!=role:raise ValueError('보호 분할 오류')
        primary=labels[k]['primary']
        if len(primary)==1:
            a=next(iter(primary))
            sign=1. if a=='JACK' else -1.
            edge=rivals[i,-1] if sign==1. else axis[i,AXES.index(a)]
        elif 'JACK' in labels[k]['positive']:
            sign=1.;edge=rivals[i,-2]
        else:sign=edge=0.
        data.append((i,r['family'],int(r['fold']),sign,edge))
    return data
def family_weight(groups):
    counts=Counter(groups)
    w=np.array([1./counts[g] for g in groups])
    return w/w.sum()
def block(data,matrix,base):
    ids=np.array([v[0] for v in data]);family=[v[1] for v in data]
    tagged=np.array([v[3]!=0 for v in data])
    if not tagged.any():raise ValueError('훈련 순위 근거 없음')
    dirs=np.array([v[3] for v in data])[tagged]
    return (matrix[ids[tagged]]*dirs[:,None], np.array([v[4] for v in data])[tagged]*dirs/100.,
            family_weight([v[1] for v in data if v[3]]), matrix[ids],base[ids]/100.,family_weight(family))
def design_synthetic(s,scale):
    out=defaultdict(list); index={tuple(d):v for d,v in zip(s['design'].tolist(),s['matrix'])}
    for (role,n,gap,kind),left in index.items():
        if kind!='single':continue
        unit=max(1.,left[0])/100.
        for a,b in PAIRS:
            aa=index[role,n,gap,a];bb=index[role,n,gap,b]
            out[role].append((aa-bb)/scale/unit)
    return {k:np.array(v) for k,v in out.items()}
def metrics(beta,block,synth):
    rank,limit,rw,X,old,w=block
    rv=np.minimum(rank@beta-limit,0.)
    sv=np.minimum(synth@beta-.12,0.)
    diff=X@beta-old
    return np.array([rw@(rv*rv),np.mean(sv*sv),w@(diff*diff)])
def fit(block,synth,prior,grid):
    rank,limit,rw,X,old,w=block
    anchor,aux,reg=grid
    def objective(b):
        dr=np.minimum(rank@b-limit,0.)
        ds=np.minimum(synth@b-.12,0.)
        delta=X@b-old
        prior_diff=b-prior
        value=rw@(dr*dr)+aux*np.mean(ds*ds)+anchor*(w@(delta*delta))+reg*(prior_diff@prior_diff)
        grad=2*(rank.T@(rw*dr)+aux*(synth.T@ds)/len(ds)+anchor*(X.T@(w*delta))+reg*prior_diff)
        return value,grad
    result=minimize(objective,prior,jac=True,method='L-BFGS-B',bounds=[(0.,None)]*len(prior),
                    options={'ftol':1e-13,'gtol':3e-8,'maxiter':800,'maxls':60})
    if not result.success or not np.isfinite(result.fun):raise RuntimeError(result.message)
    return result.x,result.nit
def summary_metrics(beta,block,synth):
    m=metrics(beta,block,synth)
    rank,limit,w,*_=block
    return dict(role_rms_points=float(np.sqrt(m[0])*100),family_weighted_ordinal_pass=float(w@((rank@beta)>=limit)),
                synthetic_margin_pass=float(np.mean(synth@beta>=.12-1e-9)), synthetic_order_pass=float(np.mean(synth@beta>1e-10)),
                drift_rms_points=float(np.sqrt(m[2])*100),rank_supported=len(w))
def train(root):
    work=root/'radarlearn-20261204/returns';data=work.parent/'data'
    lock=(work/'train.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    x=np.load(work/'real.npz');s=np.load(work/'synthetic.npz')
    keys=x['md5'].tolist();base=x['base'];axis=x['axis'];pos={k:i for i,k in enumerate(keys)}
    raw=np.column_stack((base,x['x'][:,0,:]))
    tr=make_real(data,'train',keys,pos,axis);sel=make_real(data,'select',keys,pos,axis)
    families=sorted({r[1] for r in tr})
    if set(families)&{r[1] for r in sel}:raise ValueError('원곡 중복')
    scale=np.sqrt(np.mean(raw[[r[0] for r in tr]]**2,axis=0));scale[scale==0]=1.
    X=raw/scale; prior=np.zeros(X.shape[1]);prior[0]=scale[0]/100.
    synth=design_synthetic(s,scale)
    selection=block(sel,X,base)
    sources=[Path(__file__),HERE/'extract.py',HERE/'synthetic.py',HERE/'returns.hpp',HERE/'probe.cpp',HERE/'protocol.md',work/'real.npz',work/'synthetic.npz']
    sources += [data/r/file for r in ('train','select') for file in ('charts.tsv','labels.tsv')]
    identity={str(i)+'-'+p.name:sha(p) for i,p in enumerate(sources)}
    sig=digest(json.dumps(identity,sort_keys=True));folder=work/'fits'/sig;folder.mkdir(parents=True,exist_ok=True)
    write(folder/'identity.json',identity)
    path=folder/'trials.jsonl'
    old={}
    if path.exists():
        for line in path.read_text().splitlines():
            row=json.loads(line);key=(row['grid'],row['replicate'])
            if key in old:raise ValueError('중복 적합')
            old[key]=row
    for rep in range(8):
        included=set(sorted(families,key=lambda g:digest(f'returns/{rep}/{g}'))[:len(families)*4//5])
        sub=block([r for r in tr if r[1] in included],X,base)
        for g,config in enumerate(GRID):
            if (g,rep) in old:continue
            b,it=fit(sub,synth['train'],prior,config)
            losses=metrics(b,selection,synth['select'])
            rec=dict(grid=g,replicate=rep,iterations=it,b=b.tolist(),select_loss=float(losses@np.array([.55,.35,.10])))
            with path.open('a') as f:
                f.write(json.dumps(rec)+'\n');f.flush();os.fsync(f.fileno())
            old[g,rep]=rec
    best=min(range(len(GRID)),key=lambda g:(np.mean([old[g,i]['select_loss'] for i in range(8)]),g))
    final_path=folder/'final.json'
    if final_path.exists():b=np.array(json.loads(final_path.read_text())['b'])
    else:
        b,it=fit(block(tr,X,base),synth['train'],prior,GRID[best])
        write(final_path,dict(b=b.tolist(),iterations=it,grid=best))
    weights=100*b/scale;pred=raw@weights;table=axis.copy();table[:,3]=pred
    with (work/'predictions.partial').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['md5',*AXES])
        w.writerows((k,*v) for k,v in zip(keys,table))
    (work/'predictions.partial').replace(work/'predictions.tsv')
    oof=[]
    for fold in sorted({r[2] for r in tr}):
        vals=[r for r in tr if r[2]==fold];train_fold=[r for r in tr if r[2]!=fold]
        if set(r[1] for r in vals)&set(r[1] for r in train_fold):raise ValueError('fold 가족 중복')
        lo=folder/f'fold-{fold}.json'
        if lo.exists():bb=np.array(json.loads(lo.read_text())['b'])
        else:
            bb,it=fit(block(train_fold,X,base),synth['train'],prior,GRID[best]);write(lo,dict(b=bb.tolist(),iterations=it))
        for i,_,_,_,_ in vals:oof.append((keys[i],fold,float(100*(X[i]@bb))))
    with (work/'train-oof.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['md5','fold','JACK']);w.writerows(sorted(oof))
    report=dict(version=sig,weights=weights.tolist(),selection_grid=GRID[best],grid=best,training_families=len(families),
        train_rows=len(tr),select_rows=len(sel),search_fits=len(old),full_fit=1,oof_fits=len({r[2] for r in tr}),
        synthetic_train_pairs=len(synth['train']),synthetic_select_pairs=len(synth['select']),synthetic_audit_pairs=len(synth['audit']),
        train_baseline=summary_metrics(prior,block(tr,X,base),synth['train']),train=summary_metrics(b,block(tr,X,base),synth['train']),
        select_baseline=summary_metrics(prior,selection,synth['select']),select=summary_metrics(b,selection,synth['select']),
        synthetic_audit=dict(S_order=float(np.mean(synth['audit']@prior>1e-10)),candidate_order=float(np.mean(synth['audit']@b>1e-10))),
        raw_prediction_sha256=sha(work/'predictions.tsv'),native_sha256=sha(root/'tabletransfer/native.tsv'),
        fit_data=['train'],selection_data=['select'],clock='S canonical microsecond keyboard times, physical speed',additional_axes_changed=0)
    write(work/'frozen.json',report)
    write(work/'weights.json',weights.tolist())
    (work/'weights.txt').write_text(' '.join(format(v,'.17g') for v in weights)+'\n')
    print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);train(p.parse_args().private)
