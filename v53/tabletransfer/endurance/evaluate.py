"""동일한 누적 손 일량 측정의 원래 순서와 셔플을 기존 중첩 S의 오차에서 비교한다."""
import argparse
import csv
import fcntl
import hashlib
import io
import inspect
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

for opt in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[opt]='1'
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from anchor_native import rounded
from anchor_strict import targets
from anchor_transfer import robust
from learn import ALLOWED, put_npz, records, sha, weights, write_json
import lamp_intervals as lamps

REPS=('select','confirm')
GAUGES=('easy','hard')
MODELS=('S','intercept','real','shuffle')
BASE_SIGNATURE='f1d0de6bcfcd23539fd017de5cc2a608ec913a219398a068aed4e7227b60498e'
EXPECTED='fb9eeed39001f1d6536c96b39430bf3b7735fcde1b2800e0d1a07cf152e896ee'
COLS=[f'r{r}_{d}_{m}_{s}' for r in (12,24,48) for d in ('keyboard','controller')
      for m in ('peak_leading','peak_other','tail_leading','tail_other') for s in ('mean','span')]


def features(path,md):
    labels=['md5']+[p+'_'+c for p in ('real','shuffle') for c in COLS]
    order={k:i for i,k in enumerate(md)}
    seen=set()
    values=np.full((len(md),2,len(COLS)),np.nan)
    with path.open() as f:
        data=csv.reader(f,delimiter='\t')
        if next(data)!=labels:
            raise ValueError('고정 열 명세와 추출기 불일치')
        for row in data:
            key=row[0]
            if key in order:
                if key in seen or len(row)!=len(labels):
                    raise ValueError('특징 행 중복 또는 잘못된 형식')
                values[order[key]]=np.asarray(row[1:],float).reshape(2,len(COLS))
                seen.add(key)
    if not np.all(np.isfinite(values)&(values>=0)):
        raise ValueError('개발 차분 특징 누락/음수')
    return values


def transform(x,tr,w):
    z=np.log1p(x)
    mean=w@z[tr]
    sd=np.sqrt(w@((z[tr]-mean)**2))
    sd=np.where(sd>1e-12,sd,1.)
    return np.column_stack((np.ones(len(z)),(z-mean)/sd)),mean,sd


def compare_cpp(exe,base,raw,model,reference):
    n=len(base)
    b=io.BytesIO()
    b.write(struct.pack('<II',n,len(COLS)))
    def put(v):
        b.write(np.asarray(v,dtype='<f8',order='C').tobytes())
    put(model['intercept'])
    for arm in ('real','shuffle'):
        for key in ('coef','mean','sd'):
            put(model[arm+'_'+key])
    put(np.column_stack((base,raw.reshape(n,-1))))
    result=subprocess.run([exe],input=b.getvalue(),stdout=subprocess.PIPE,check=True)
    cpp=np.frombuffer(result.stdout,dtype='<f8').reshape(n,2,3)
    diff=abs(reference-cpp[:,0,:]).max(axis=0)
    display=(rounded(reference)!=cpp[:,1,:]).sum(axis=0)
    if diff.max()>1e-8 or np.any(display):
        raise ValueError('C++ 추론 불일치')
    return diff


def paired(err,family):
    fam,idx,count=np.unique(family,return_inverse=True,return_counts=True)
    totals=np.column_stack([np.bincount(idx,weights=err[:,j]) for j in range(err.shape[1])])
    rng=np.random.default_rng(531206)
    reps=[]
    for _ in range(50):
        draw=rng.integers(len(fam),size=(100,len(fam)))
        reps.append(totals[draw].sum(1)/count[draw].sum(1)[:,None])
    cis=np.quantile(np.concatenate(reps),(.025,.975),axis=0)
    return {name:dict(delta=float(err[:,i].mean()),ci95=cis[:,i].tolist()) for i,name in enumerate(('minus_S','minus_shuffle'))}


def extra(y,score,fam):
    truth=np.rint(y*100)
    p=np.rint(score*100)
    details={}
    for j,name in enumerate((*GAUGES,'gap')):
        yy=truth[:,j] if j<2 else truth[:,1]-truth[:,0]
        pp=p[:,j] if j<2 else p[:,1]-p[:,0]
        ok=np.isfinite(yy)
        e=abs(pp[ok]-yy[ok,None])/100.
        metrics=dict(n=int(ok.sum()),families=len(set(fam[ok])),
                     difference=paired(e[:,[2,2]]-e[:,[0,3]],fam[ok]))
        if j<2:
            for band,take in [('below25',yy[ok]<2500),('25to28',(yy[ok]>=2500)&(yy[ok]<=2800)),('above28',yy[ok]>2800)]:
                b=yy[ok][take]
                metrics[band]=dict(n=len(b))
                if len(b):
                    for arm,model in enumerate(MODELS):
                        q=e[take,arm]
                        metrics[band][model]=dict(mae=float(q.mean()),median=float(np.median(q)),p90=float(np.quantile(q,.9)),
                             worst=float(q.max()),strict_hits=int((q<np.where(b<2500,.30,.20)).sum()) if band!='above28' else None)
        details[name]=metrics
    return details


def pass_gate(a,b):
    targets=(*GAUGES,'gap')
    return (all(b[g]['mae']<=a[g]['mae'] for g in targets) and any(b[g]['mae']<a[g]['mae'] for g in targets)
            and all(b[g]['p90']<=a[g]['p90'] and b[g]['strict_hits']>=a[g]['strict_hits'] for g in GAUGES))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('root','feature_file','entries'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--public',type=Path)
    args=ap.parse_args()
    if args.root.resolve().is_relative_to(HERE.parents[2]):
        ap.error('비공개 저장 위치를 지정하세요')
    out=args.root/'endurance'
    out.mkdir(exist_ok=True,parents=True)
    with (out/'eval.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        evaluate(args,out)


def evaluate(args,out):
    root=args.root
    nested=root/'nested-s'
    manifest=json.loads((nested/'manifest.json').read_text())
    if manifest['signature']!=BASE_SIGNATURE or sha(HERE/'eval-protocol.md')!=EXPECTED:
        raise ValueError('S 또는 실험 사전 명세 변경')
    tags=[r+str(i) for r in REPS for i in range(4)]+['final']
    for tag in tags:
        if sha(nested/(tag+'.npz'))!=manifest['splits'][tag]['sha256']:
            raise ValueError('중첩 S 체크섬 불일치')
    with np.load(nested/'final.npz',allow_pickle=False) as f:
        md,fam=f['md5'],f['family']
    split={r['md5']:r for r in records(root/'splits.tsv')}
    if len(md)!=1568 or len(set(fam))!=1071 or any(split[k]['role'] not in ALLOWED or split[k]['family']!=v for k,v in zip(md,fam)):
        raise ValueError('고정 개발 역할/원곡군 불일치')
    y=targets(args.entries,md,split)
    if np.isfinite(y).sum(0).tolist()!=[744,735]:
        raise ValueError('공개값 분모 불일치')
    path=args.feature_file
    signature=sha(path)
    raw=features(path,md)
    if sha(path)!=signature:
        raise ValueError('특징 읽는 도중 입력 변경')
    ident=dict(ordered_and_shuffled=signature,protocol=EXPECTED,code=sha(Path(__file__)),cpp=sha(HERE/'eval.cpp'),
               inputs=sha(args.entries),split=sha(root/'splits.tsv'),nested=sha(nested/'manifest.json'))
    funcs=(lamps.score,lamps.metrics,robust,weights,targets,rounded,sha,put_npz,write_json,records)
    ident['shared_functions']=hashlib.sha256('\n'.join(inspect.getsource(fn) for fn in funcs).encode()).hexdigest()
    stamp=hashlib.sha256(json.dumps(ident,sort_keys=True).encode()).hexdigest()
    job=out/'evaluation'/stamp
    job.mkdir(exist_ok=True,parents=True)
    write_json(job/'identity.json',ident)
    report=dict(identity=stamp,features_sha=signature,protocol=EXPECTED,new_hypotheses=1,refit_S=0,charts=len(md),families=len(set(fam)),
                order_sensitive_charts=int(np.any(raw[:,0]!=raw[:,1],axis=1).sum()),features_per_model=len(COLS),
                actual_fits=dict(intercept=18,real=18,shuffle=18),protected_forecasts=0,partitions={},passed=True)
    all_oof={r:np.full((len(md),2,len(MODELS)),np.nan) for r in REPS}
    coverage={r:np.zeros(len(md),int) for r in REPS}
    cppmax=np.zeros(3)
    cpp_n=0
    with tempfile.TemporaryDirectory() as temp:
        exe=Path(temp)/'eval'
        subprocess.run(['c++','-std=c++17','-O2','-ffp-contract=off',str(HERE/'eval.cpp'),'-o',str(exe)],check=True)
        for tag in tags:
            with np.load(nested/(tag+'.npz'),allow_pickle=False) as d:
                if not np.array_equal(md,d['md5']) or not np.array_equal(fam,d['family']):
                    raise ValueError('분할마다 식별자 또는 곡군 순서 변경')
                tr,va,base=d['train'],d['val'],d['base']
            if (tr&va).any() or not (tr|va).all() or set(fam[tr]) & set(fam[va]):
                raise ValueError('S 바깥 분할 누출 또는 누락')
            vals=np.full((len(md),2,len(MODELS)),np.nan)
            for j,g in enumerate(GAUGES):
                take=tr & np.isfinite(y[:,j])
                w=weights(fam[take])
                response=y[take,j]-base[take,j]
                designs=[transform(raw[:,a],take,w) for a in range(2)]
                path=job/(tag+'-'+g+'.npz')
                if not path.exists():
                    b,_=robust(np.ones((take.sum(),1)),response,w)
                    ck=dict(intercept=b)
                    for arm,(z,m,sd) in zip(('real','shuffle'),designs):
                        b,it=robust(z[take],response,w)
                        ck.update({arm+'_coef':b,arm+'_mean':m,arm+'_sd':sd,arm+'_iterations':it})
                    put_npz(path,**ck)
                with np.load(path,allow_pickle=False) as f:
                    model={k:f[k] for k in f.files}
                if tag=='final':
                    continue
                vals[va,j,0]=base[va,j]
                vals[va,j,1]=base[va,j]+model['intercept'][0]
                for a,(arm,(z,m,sd)) in enumerate(zip(('real','shuffle'),designs)):
                    if not np.array_equal(model[arm+'_mean'],m) or not np.array_equal(model[arm+'_sd'],sd):
                        raise ValueError('훈련 표준화 중단점 불일치')
                    vals[va,j,2+a]=base[va,j]+z[va]@model[arm+'_coef']
                cppmax=np.maximum(cppmax,compare_cpp(exe,base[va,j],raw[va],model,vals[va,j,1:]))
                cpp_n+=int(va.sum())
            if tag!='final':
                all_oof[tag[:-1]][va]=vals[va]
                coverage[tag[:-1]][va]+=1
    for rep,p in all_oof.items():
        if not (coverage[rep]==1).all() or not np.isfinite(p).all():
            raise ValueError('중복·누락·무한 예측')
        m={name:lamps.score(y,p[:,:,a]) for a,name in enumerate(MODELS)}
        gates={name:pass_gate(m[name],m['real']) for name in ('S','shuffle')}
        report['partitions'][rep]=dict(metrics=m,gate=gates,paired=extra(y,p,fam))
        report['passed'] &= all(gates.values())
        put_npz(job/(rep+'-oof.npz'),md5=md,scores=p)
    report['native']=dict(chart_gauges=cpp_n,display_mismatches=0,max_abs=dict(zip(MODELS[1:],map(float,cppmax))))
    write_json(job/'result.json',report)
    if args.public:
        if args.public.exists() and json.loads(args.public.read_text())!=report:raise ValueError('다른 공개 집계')
        write_json(args.public,report)
    print(job,report['passed'],cpp_n,flush=True)


if __name__=='__main__':
    os.umask(0o077)
    main()
