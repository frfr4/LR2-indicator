"""동일한 원시 손동작 기저에서 난도 출처별 독립 기울기를 공유 계수에 연결한다."""
import argparse
import fcntl
import hashlib
import inspect
import json
import os
from pathlib import Path

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key] = '1'

import numpy as np
import scipy
from scipy.linalg import solve

import learn
import lamp_intervals as lamps
from learn import ALLOWED, put_npz, resolve, sha, split_fold, weights, write_json

HERE = Path(__file__).resolve().parent
TASKS = ('walkure','komasan','walkure2020')
GAUGES = ('easy','hard')
COMMON = .01
DEVIATION = .03
RANDOM_SEED = 531204903
UNITS = 48


def scale(x, weight):
    mean = weight@x
    sd = np.sqrt(weight@((x-mean)**2))
    return mean,np.where(sd>1e-12,sd,1.)


def projection(width):
    rng = np.random.default_rng(RANDOM_SEED)
    bank = rng.standard_normal((width,UNITS))
    bank /= np.linalg.norm(bank,axis=0)
    return bank,rng.uniform(-1.,1.,UNITS)


def design(x, train, family):
    mean, sd = scale(x[train],weights(family[train]))
    bank,bias = projection(x.shape[1])
    standard = (x-mean)/sd
    # 출력은 부호 제한 없는 원래 선형항과 고정 무한 ReLU 응답의 합이다.
    h = np.maximum(standard@bank+bias,0.)
    hm,hs = scale(h[train],weights(family[train]))
    z = np.column_stack((standard,(h-hm)/hs))
    return z,dict(raw_mean=mean,raw_sd=sd,bank=bank,bias=bias,relu_mean=hm,relu_sd=hs)


def stats(x, targets, families, train):
    grams, moments, scales_, means, centers, counts = [], [], [], [], [], []
    for y in targets:
        take = train & np.isfinite(y)
        if take.sum()<2:
            raise ValueError('출처별 훈련 관측 부족')
        w = weights(families[take])
        center = w@x[take]
        ym,ys = scale(y[take],w)
        z = x[take]-center
        response = (y[take]-ym)/ys
        grams.append(z.T@(w[:,None]*z))
        moments.append(z.T@(w*response))
        means.append(ym)
        scales_.append(ys)
        centers.append(center)
        counts.append((int(take.sum()),len(set(families[take]))))
    return np.array(grams),np.array(moments),np.array(centers),np.array(means),np.array(scales_),np.array(counts)


def coefficients(grams,rhs):
    """공통 β 및 편차 δ에 제곱 벌점을 둔 양의 정부호 정규방정식을 푼다."""
    tasks,width = rhs.shape
    eye = np.eye(width)
    # β를 소거하면 각 출처별 순기울기의 블록 사이에 아래의 공통 항이 생긴다.
    coupling = DEVIATION**2/(COMMON+tasks*DEVIATION)
    system = np.kron(np.ones((tasks,tasks)),-coupling*eye)
    for t,g in enumerate(grams):
        sl = slice(t*width,(t+1)*width)
        system[sl,sl] += g + DEVIATION*eye
    beta = solve(system,rhs.ravel(),assume_a='pos').reshape(tasks,width)
    common = DEVIATION*beta.sum(axis=0)/(COMMON+tasks*DEVIATION)
    return beta,common


def original(keys,aliases,split,prepared,nested):
    with np.load(prepared,allow_pickle=False) as f:
        md,fold=f['md'],f['fold']
    baseline=np.full((len(keys),2),np.nan)
    manifest=json.loads((nested/'manifest.json').read_text())
    if manifest['signature']!='2268d339dbbc0972f6c9fffbbfccafc25ae27a1da704732882c861722c847d20':
        raise ValueError('기준 S 서명 불일치')
    for k in range(4):
        tag=f'select{k}'
        path=nested/(tag+'.npz')
        if sha(path)!=manifest['splits'][tag]['sha256']:
            raise ValueError('기존 S OOF SHA 불일치')
        with np.load(path,allow_pickle=False) as f:
            indices=np.flatnonzero(f['val'])
            preds=f['base'][indices]
        for idx,p in zip(indices,preds):
            key=str(md[idx])
            i=aliases.get(key)
            if i is not None and key==keys[i] and split[key]['blocked_folds']==str(fold[idx]):
                baseline[i]=p
    return baseline


def fit(x,target,family,tr,cache):
    z,scaling=design(x,tr,family)
    if not cache.exists():
        gram,rhs,center,mean,sd,counts=stats(z,target,family,tr)
        one,_=coefficients(gram[:1],rhs[:1])
        multi,common=coefficients(gram,rhs)
        put_npz(cache,**scaling,one=one,multi=multi,common=common,deviation=multi-common,
                center=center,ymean=mean,ysd=sd,counts=counts,training_sha=hashlib.sha256(tr.tobytes()).hexdigest())
    with np.load(cache,allow_pickle=False) as f:
        if str(f['training_sha'])!=hashlib.sha256(tr.tobytes()).hexdigest() or not all(np.array_equal(f[k],a) for k,a in scaling.items()):
            raise ValueError('적합 체크포인트 지문 불일치')
        if not np.allclose(f['multi'],f['common']+f['deviation']):
            raise ValueError('공통 계수와 출처 편차 산술 불일치')
        if not all(np.isfinite(f[k]).all() for k in ('one','multi','center','ymean','ysd')):
            raise ValueError('적합 결과가 유한하지 않습니다')
        return (z, {k:f[k] for k in ('one','multi','center','ymean','ysd','counts')})


def predict(z,model):
    controls = (z-model['center'][0])@model['one'][0]*model['ysd'][0]+model['ymean'][0]
    heads = np.column_stack([(z-model['center'][t])@model['multi'][t]*model['ysd'][t]+model['ymean'][t] for t in range(3)])
    return controls,heads


def task_errors(y,model,ref):
    take=np.isfinite(y)&np.isfinite(model)&np.isfinite(ref)
    e=np.abs(model[take]-y[take])
    n=np.abs(ref[take]-y[take])
    return dict(n=len(e),mae=float(e.mean()),constant_mae=float(n.mean()),rmse=float(np.sqrt(np.mean(e**2))),
                constant_rmse=float(np.sqrt(np.mean(n**2))))


def run(a):
    root=a.root
    if sha(root/'splits.tsv')!=a.split_sha or json.loads((root/'split-manifest.json').read_text())['split_sha256']!=a.split_sha:
        raise ValueError('교정된 분할 지문을 확인하세요')
    native_before=sha(root/'native.tsv')
    keys,family,roles,split,original_alias,all_rows=resolve(root)
    active=np.flatnonzero(np.isin(roles,list(ALLOWED)))
    if set(family[active]) & set(family[~np.isin(roles,list(ALLOWED))]):
        raise ValueError('개발·보호 원곡군 중복')
    loc={index:i for i,index in enumerate(active)}
    aliases={k:loc[i] for k,i in original_alias.items() if i in loc}
    keys,family=keys[active],family[active]
    xs,avail,cols=lamps.physical([all_rows[i] for i in active])
    if not all(len(x)==len(keys) for x in xs):
        raise ValueError('특징·표본 불일치')
    y,intervals,conflicts=lamps.labels(json.loads(a.entries.read_text()),root/'komasan',aliases,len(keys))
    history,old_counts=lamps.old_points(root/'topcheck',aliases,len(keys))
    closed=np.isfinite(intervals).all(axis=2)
    open_ends=np.isinf(intervals).any(axis=2)
    koma=np.full_like(y,np.nan)
    koma[closed]=intervals[closed].mean(axis=1)
    targets=np.stack((y,koma,history[:,:,0]),axis=2)
    targets[~avail,0,:]=np.nan
    baseline=original(keys,aliases,split,a.prepared,a.nested)
    baseline[~avail,0]=np.nan
    files=[Path(__file__).resolve(),root/'splits.tsv',root/'native.tsv',
           a.entries,a.prepared,a.nested/'manifest.json',root/'komasan/easy.json',root/'komasan/hard.json',
           *sorted((root/'topcheck').glob('walkure2020-*.csv'))]
    inputs={p.name:sha(p) for p in files}
    shared = (learn.atomic,learn.put_npz,learn.records,learn.resolve,learn.sha,learn.split_fold,learn.weights,
              learn.write_json,lamps.interval,lamps.labels,lamps.old_points,lamps.physical,lamps.metrics,
              lamps.score,lamps.passing)
    shared_source = '\n'.join(inspect.getsource(fn) for fn in shared)
    inputs['shared_functions'] = hashlib.sha256(shared_source.encode()).hexdigest()
    if set(learn.ALLOWED)!={'historical_train','new_train'} or tuple(lamps.LAMPS)!=GAUGES:
        raise ValueError('공유 함수가 참조하는 개발 범위·램프 변경')
    if inputs['native.tsv']!=native_before or inputs['splits.tsv']!=a.split_sha:
        raise ValueError('입력이 읽는 동안 바뀌었습니다')
    identity=dict(inputs=inputs,split=a.split_sha,common=COMMON,deviation=DEVIATION,seed=RANDOM_SEED,
                  relu=UNITS,numpy=np.__version__,scipy=scipy.__version__,columns=cols)
    stamp=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    job=root/'multitask'/stamp
    job.mkdir(parents=True,exist_ok=True)
    write_json(job/'identity.json',identity)
    report=dict(stamp=stamp,split=a.split_sha,source_hash=inputs[Path(__file__).name],new_hypotheses=1,
                matched_gauge_fits=0,combined_gauge_fits=0,task_heads_per_joint_fit=3,
                charts=len(keys),families=len(set(family)),motion_columns=len(cols),random_units=UNITS,
                protected_forecasts=0,source_conflicts=conflicts,old_conflicts=[old_counts[g+'_conflicts'] for g in GAUGES],
                dropped_open_bounds=dict(zip(GAUGES,map(int,open_ends.sum(axis=0)))),partitions={},counts={})
    for j,g in enumerate(GAUGES):
        report['counts'][g]={s:int(np.isfinite(targets[:,j,t]).sum()) for t,s in enumerate(TASKS)}
    for name in ('select','confirm','final'):
        folds=split_fold(family,name) if name!='final' else np.zeros(len(keys),int)
        control=np.full((len(keys),2),np.nan)
        multi=np.full((len(keys),2,3),np.nan)
        const=np.full_like(multi,np.nan)
        hits=np.zeros(len(keys),int)
        splits={}
        for k in (range(4) if name!='final' else [0]):
            test=(folds==k) if name!='final' else np.zeros(len(keys),bool)
            train=~test
            if set(family[train])&set(family[test]):
                raise ValueError('학습·평가 원곡군 중복')
            tag=name+str(k)
            splits[tag]={}
            for j,g in enumerate(GAUGES):
                # 동일 학습 차분 집합에서 출처별/대조별 기저를 공유한다.
                valid=train & (avail if j==0 else np.ones(len(keys),bool))
                z,model=fit(xs[j],targets[:,j,:].T,family,valid,job/(tag+'-'+g+'.npz'))
                splits[tag][g]={t:dict(charts=int(row[0]),families=int(row[1])) for t,row in zip(TASKS,model['counts'])}
                if test.any():
                    use=test & (avail if j==0 else np.ones(len(keys),bool))
                    control[use,j],multi[use,j,:]=predict(z[use],model)
                    const[use,j,:]=model['ymean']
                report['matched_gauge_fits']+=1
                report['combined_gauge_fits']+=1
            hits[test]+=1
        if name=='final':
            report['final']=splits
            continue
        if not (hits==1).all():
            raise ValueError('개발 검증 재사용 또는 누락')
        # 이 차이는 현재 Walkure용 head에 한정한다.
        estimate=multi[:,:,0]
        adjusted=baseline+(estimate-control)
        truth=targets[:,:,0]
        matched,model=lamps.score(truth,control),lamps.score(truth,estimate)
        standard,product=lamps.score(truth,baseline),lamps.score(truth,adjusted)
        errors={g:{t:task_errors(targets[:,j,n],multi[:,j,n],const[:,j,n]) for n,t in enumerate(TASKS)} for j,g in enumerate(GAUGES)}
        selected=dict(matched=lamps.passing(matched,model),S=lamps.passing(standard,product))
        report['partitions'][name]=dict(folds=splits,matched=matched,multitask=model,S_oof=standard,
                       S_plus_difference=product,eligibility=selected,head_oof=errors)
        put_npz(job/(name+'-oof.npz'),md=keys,fold=folds,matched=control,multi=multi,S=baseline)
    report['eligible']=all(all(p['eligibility'].values()) for p in report['partitions'].values())
    write_json(job/'result.json',report)
    if a.public:
        if a.public.exists() and json.loads(a.public.read_text())!=report:
            raise ValueError('공개 집계가 기존 버전과 다릅니다. 새 파일을 지정하세요')
        write_json(a.public,report)
    print(job,report['eligible'])


def smoke():
    rng=np.random.default_rng(125)
    x=rng.normal(size=(56,5))
    tasks=np.stack([x[:,0]+x[:,1],100+10*x[:,0],-50+6*x[:,4]])
    fam=np.repeat(np.arange(28),2)
    tr=np.arange(56)<40
    z,_=design(x,tr,fam)
    gm,rhs,c,m,s,_=stats(z,tasks,fam,tr)
    bet,common=coefficients(gm,rhs)
    # 공통/편차에 대해 원래 목적함수의 1차 미분을 직접 검산한다.
    assert np.allclose(sum(COMMON*common/3 - DEVIATION*(b-common) for b in bet),0,atol=1e-9)
    assert np.allclose(np.einsum('tij,tj->ti',gm,bet)-rhs+DEVIATION*(bet-common),0,atol=1e-9)
    tasks[:,~tr]=1e5
    gr2,rhs2,*_=stats(z,tasks,fam,tr)
    assert np.array_equal(rhs,rhs2) and np.array_equal(gm,gr2)
    print('다중 과제 정상방정식·바깥 정답 교란 검산 통과')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_subparsers(dest='mode',required=True)
    mode.add_parser('smoke')
    job=mode.add_parser('train')
    for name in ('root','entries','prepared','nested'):
        job.add_argument(name,type=Path)
    job.add_argument('--split-sha',required=True,help='교정 완료한 splits.tsv SHA-256')
    job.add_argument('--public',type=Path)
    args=ap.parse_args()
    if args.mode=='smoke':
        smoke()
        return
    if args.root.resolve().is_relative_to(HERE.parents[1]):
        ap.error('비공개 출력 경로를 사용하세요')
    with (args.root/'multitask.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run(args)


if __name__=='__main__':
    os.umask(0o077)
    main()
