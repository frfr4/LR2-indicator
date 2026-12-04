"""공통 선수의 상대 차이를 S의 중첩 교차적합 잔차에 직접 연결하는 2차 연구."""
import argparse
import csv
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path

import numpy as np
from scipy.linalg import solve

from evidence import features, packed_records, physical, sha
from train import HERE, atomic, explicit_splits, graph, metrics, native_base, save_json

VIEWS = (0,1,3,4,6,7,9,10)
MIN_PLAYERS = (35,100,250)
TRUST = (0., .67)
RIDGE = (.003,.015,.075,.375,1.875,9.375)
PAIR = (.002,.008,.032,.128,.512,2.048)
GRID = list(itertools.product(VIEWS,MIN_PLAYERS,TRUST,RIDGE,PAIR))
CONTROL = list(itertools.product(VIEWS,RIDGE))


def baseline(dataset, name, train, valid):
    with np.load(dataset/(name+'.npz'),allow_pickle=False) as f:
        if not np.array_equal(f['train'],train) or not np.array_equal(f['val'],valid):
            raise ValueError('기준 OOF 곡군 배정 불일치: '+name)
        base=f['base']
    assert np.isfinite(base[train|valid]).all() and np.isnan(base[~(train|valid)]).all()
    return base


def design(bank, train, view):
    x=features(bank,train,view)
    mean=x[train].mean(0)
    scale=x[train].std(0)
    # 절편도 다른 계수와 같이 0 보정에 대한 벌점을 받는다.
    return np.column_stack((np.ones(len(x)), (x-mean)/np.where(scale>1e-8,scale,1.)))


def normals(d,j,Z,base,train):
    y=d['Y'][:,j]
    labelled=train & np.isfinite(y)
    _,idx,n=np.unique(d['family'][labelled],return_inverse=True,return_counts=True)
    w=1./n[idx]
    w/=w.sum()
    rows=Z[labelled]
    return rows.T @ (w[:,None]*rows), rows.T @ (w*(y[labelled]-base[labelled]))


def relative(d,j,Z,base,edges,obs,limit,power):
    a,b=edges
    common,one,two=obs[:,[0,1+2*j,2+2*j]].T
    keep=(common>=limit)&(one+two>=10)
    a,b,one,two = a[keep],b[keep],one[keep],two[keep]
    odds=np.log((one+.5)/(two+.5))
    precision=(one+.5)*(two+.5)/(one+two+1.)
    degrees=np.bincount(np.r_[a,b],minlength=len(Z))
    w=precision**power/np.sqrt(degrees[a]*degrees[b])
    w/=w.sum()
    y=d['Y'][:,j]
    known=np.isfinite(y[a])&np.isfinite(y[b])
    wq=w[known]*odds[known]
    slope=max(0., wq @ (y[b[known]]-y[a[known]]) / (wq @ odds[known]))
    target=slope*odds-(base[b]-base[a])
    diff=Z[b]-Z[a]
    return diff.T @ (w[:,None]*diff), diff.T @ (w*target)


def scores(y,pred):
    ref=np.rint(y*100)
    test=np.isfinite(ref)
    error=np.abs(np.rint(100*pred[test])-ref[test,None])
    eligible=ref[test]<=2800
    hits=(error<np.where(ref[test,None]<2500,30,20)) & eligible[:,None]
    return np.c_[error.sum(0)/100,np.quantile(error,.9,axis=0)/100,hits.sum(0),
                 np.full(pred.shape[1],test.sum())]


def screen_fold(d,banks,packed,block,train,valid,base):
    edges,obs=graph(block,d,train,banks[0][1],packed)
    stats,ablation=[],[]
    for j,gauge in enumerate(('easy','hard')):
        values,controls=[],[]
        for view in VIEWS:
            path=block/f'{gauge}-{view}.npz'
            if not path.exists():
                Z=design(banks[j],train,view)
                A,b=normals(d,j,Z,base[:,j],train)
                I=np.eye(len(b))
                check=base[valid,j,None]
                ctrl=np.array([solve(A+r*I,b,assume_a='pos') for r in RIDGE])
                c=scores(d['Y'][valid,j],check+Z[valid] @ ctrl.T)
                results=[]
                hashes=[]
                for n,power in itertools.product(MIN_PLAYERS,TRUST):
                    P,q=relative(d,j,Z,base[:,j],edges,obs,n,power)
                    for r in RIDGE:
                        coef=np.array([solve(A+w*P+r*I,b+w*q,assume_a='pos') for w in PAIR])
                        pred=check + Z[valid] @ coef.T
                        results.extend(scores(d['Y'][valid,j],pred))
                        hashes.extend(hashlib.sha256(row.tobytes()).hexdigest() for row in pred.T)
                atomic(path,lambda f:np.savez(f,stats=results,control=c,hashes=hashes))
            with np.load(path) as f:
                values.extend(f['stats'])
                controls.extend(f['control'])
                unique=f['hashes']
                if len(np.unique(unique))!=len(unique):
                    raise ValueError('동일 예측 구성 중복')
        stats.append(values)
        ablation.append(controls)
    return np.array(stats),np.array(ablation)


def summarize(folds):
    a=np.stack(folds)
    # b = [차분가중 MAE, 분할별 p90 평균, 엄격 일치 차분 수, 참조 차분 수]
    b=np.sum(a,axis=0)
    b[:,:,0]/=b[:,:,3]
    b[:,:,1]/=len(a)
    return b


def choose(initial, confirm, j):
    # 두 번째 분할에서는 첫 분할의 상위 12개 중 하나만 고른다.
    # p90과 엄격 일치까지 정해진 목적함수에 넣어 실제 S 위에서 평가한다.
    def loss(row):
        return row[0]+.15*row[1]-.30*row[2]/row[3]
    top=sorted(range(len(initial[j])),key=lambda k:(loss(initial[j,k]),k))[:12]
    return min(top,key=lambda k:(max(loss(initial[j,k]),loss(confirm[j,k])),k))


def fixed(d,banks,packed,block,train,valid,base,keys,controls=False):
    edges,obs=graph(block,d,train,banks[0][1],packed)
    changes=[]
    details=[]
    for j,key in enumerate(keys):
        if controls: view,r=CONTROL[key]
        else: view,limit,power,r,w=GRID[key]
        Z=design(banks[j],train,view)
        A,b=normals(d,j,Z,base[:,j],train)
        if not controls:
            P,q=relative(d,j,Z,base[:,j],edges,obs,limit,power)
            A=A+w*P
            b=b+w*q
        coef=solve(A+r*np.eye(len(A)),b,assume_a='pos')
        delta=Z[valid] @ coef
        changes.append(delta)
        details.append(dict(id=int(key),hash=hashlib.sha256(coef.tobytes()).hexdigest()))
    return np.column_stack(changes),details


def passes(prior,current):
    return (all(c['mae'] < p['mae'] for p,c in zip(prior,current))
            and all(current[j]['strict'] >= prior[j]['strict'] for j in range(2)))


def main(args):
    prepared,dataset,scratch=[p.resolve() for p in (args.prepared,args.nested,args.scratch)]
    if scratch.is_relative_to(HERE.parents[1]): raise ValueError('개인 계산은 Git 밖에 둡니다')
    deps=[HERE/'evidence.py',HERE/'train.py',Path(__file__),dataset/'manifest.json',
          prepared/'s_inputs.npz',prepared/'native_s.tsv',prepared/'observations.zip']
    stamps={str(p.name):sha(p) for p in deps}
    for p in sorted(dataset.glob('*.npz')): stamps['baseline/'+p.name]=sha(p)
    from importlib.metadata import version
    stamps['numpy']=version('numpy')
    stamps['scipy']=version('scipy')
    run_dir=scratch/hashlib.sha256(json.dumps(stamps,sort_keys=True).encode()).hexdigest()
    run_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    lock=(run_dir/'run.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    save_json(run_dir/'inputs.json',stamps)
    with np.load(prepared/'s_inputs.npz') as f:
        d={k:f[k] for k in ['dev','fold','md','family','Y','F','hand','sequence','Z']}
    keep=d['dev'] & (d['fold']!=4)
    d['Y'][~keep]=np.nan
    banks=[physical(d,j) for j in range(2)]
    packed=packed_records(d['md'],prepared/'observations.zip',keep)
    splits=list(explicit_splits(d))[:8]
    a,b=[],[]
    for name,tr,va in splits:
        assert (keep | ~tr).all() and (keep | ~va).all()
        base=baseline(dataset,name,tr,va)
        stats,ctrl=screen_fold(d,banks,packed,run_dir/name,tr,va,base)
        a.append(stats)
        b.append(ctrl)
        print(name,flush=True)
    paired=[summarize(a[:4]),summarize(a[4:])]
    ctrl=[summarize(b[:4]),summarize(b[4:])]
    selected=[choose(*paired,j) for j in range(2)]
    ablation=[choose(*ctrl,j) for j in range(2)]
    save_json(run_dir/'frozen.json',dict(selected=selected,anchor_controls=ablation,
              selection='worst split loss among original top12',families=len(set(d['family'][keep]))))
    with (run_dir/'residual-search.tsv').open('w') as stream:
        wr=csv.writer(stream,delimiter='\t',lineterminator='\n')
        wr.writerow(['model','gauge','id','view','common','trust','ridge','pair','mae_0','p90_0',
                     'strict_0','n_0','mae_1','p90_1','strict_1','n_1'])
        for label,grid,folds in [('paired',GRID,paired),('anchors',CONTROL,ctrl)]:
            for j in range(2):
                for k,row in enumerate(grid):
                    params=row if label=='paired' else [row[0],'','',row[1],0]
                    wr.writerow([label,('EASY','HARD')[j],k,*params,*folds[0][j,k],*folds[1][j,k]])
    reports=[]
    for group in [splits[:4],splits[4:]]:
        base_all=np.full_like(d['Y'],np.nan)
        new_all,ctrl_all=base_all.copy(),base_all.copy()
        for name,tr,va in group:
            base=baseline(dataset,name,tr,va)
            base_all[va]=base[va]
            delta,_=fixed(d,banks,packed,run_dir/name,tr,va,base,selected)
            new_all[va]=base[va]+delta
            delta,_=fixed(d,banks,packed,run_dir/name,tr,va,base,ablation,True)
            ctrl_all[va]=base[va]+delta
        reports.append({k:metrics(d['Y'][keep],v[keep]) for k,v in
                        [('S',base_all),('paired',new_all),('anchors',ctrl_all)]})
    passed=all(passes(r['S'],r['paired']) for r in reports)
    result=dict(settings_per_gauge=len(GRID),control_settings_per_gauge=len(CONTROL),
                selected_models=[list(GRID[k]) for k in selected],anchor_controls=ablation,
                selected=selected,fold_reports=reports,gate=passed,charts=int(keep.sum()),
                families=len(set(d['family'][keep])),data_fingerprint=run_dir.name)
    if passed:
        empty=np.zeros(len(keep),bool)
        base=baseline(dataset,'final',keep,empty)
        # 교정은 0~3으로만 학습한다. 배포 기준 S의 네이티브 원시값에 한 번 더한다.
        change,models=fixed(d,banks,packed,run_dir/'final',keep,~empty,base,selected)
        new=native_base(prepared,d['md'])+change
        path=run_dir/'predictions.tsv'
        with path.open('w') as fp:
            wr=csv.writer(fp,delimiter='\t',lineterminator='\n')
            wr.writerow(['md5','candidate_easy','candidate_hard'])
            wr.writerows((k,*v) for k,v in zip(d['md'],new))
        result.update(weights=models,predictions_sha=sha(path))
    save_json(run_dir/'result.json',result)
    print(run_dir,passed,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared',type=Path)
    parser.add_argument('nested',type=Path)
    parser.add_argument('scratch',type=Path)
    os.umask(0o077)
    main(parser.parse_args())
