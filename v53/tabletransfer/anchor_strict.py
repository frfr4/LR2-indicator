"""기존 중첩 S/외부 OOF를 고정해 개별 엄격 허용오차를 추가한 단일 훈련 가설을 검증한다."""
import argparse
from collections import defaultdict
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from anchor_native import FIELDS, bins, invoke, rounded
from learn import ALLOWED, put_npz, records, sha, weights, write_json
import lamp_intervals as lamps

HERE=Path(__file__).resolve().parent
GAUGES=('easy','hard')
REPS=('select','confirm')
RIDGE=1.
WEIGHT=.25
WIDTH=.10
EPSILON=1e-6


def objective(b,z,target,stars,w):
    err=z@b-target
    absolute=np.abs(err)
    huber=np.where(absolute<=1.,.5*err**2,absolute-.5)
    # τ와 정답은 훈련 손실에만 쓰인다. 추론 계수·입력에는 등급별 항이 없다.
    tau=np.where(stars<25,.30,.20)
    smooth=np.sqrt(err**2+EPSILON)
    risk=expit((smooth-tau)/WIDTH)
    eligible=stars<=28
    loss=w@(huber+WEIGHT*eligible*risk)+.5*RIDGE*(b@b)
    deriv=np.clip(err,-1.,1.)+WEIGHT*eligible*risk*(1.-risk)*err/(WIDTH*smooth)
    return loss,z.T@(w*deriv)+RIDGE*b


def fit(z,y,s,family,initial):
    w=weights(family)
    target=y-s
    records_=[]
    for seed in (np.zeros_like(initial),initial):
        result=minimize(objective,seed,args=(z,target,y,w),method='L-BFGS-B',jac=True,
                        options=dict(maxiter=400,ftol=1e-14,gtol=1e-9,maxls=40))
        if not np.isfinite(result.x).all() or not np.isfinite(result.fun) or np.max(np.abs(result.jac))>2e-6:
            raise ValueError('고정 근사 손실 수렴 실패')
        records_.append(result)
    best=int(records_[1].fun<records_[0].fun)
    return records_[best].x,np.array([v.fun for v in records_]),best


def targets(path,keys,split):
    allowed={split[k]['chart_alias']:i for i,k in enumerate(keys)}
    if len(allowed)!=len(keys) or any(split[k]['role'] not in ALLOWED for k in keys):
        raise ValueError('미허용·중복 차분')
    allvals=defaultdict(set)
    for row in json.loads(path.read_text()):
        key=row.get('md5')
        if key not in split or row.get('entryType')!='chart':
            continue
        idx=allowed.get(split[key]['chart_alias'])
        if idx is None:
            continue
        if split[key]['role'] not in ALLOWED:
            raise ValueError('등가차분 보호 역할 불일치')
        for j,g in enumerate(GAUGES):
            value=row['clearDifficultyStarRatings'][g]
            if value is not None: allvals[idx,j].add(float(value))
    y=np.full((len(keys),2),np.nan)
    for (ii,j),v in allvals.items():
        if len(v)==1: y[ii,j]=next(iter(v))
    return y


def retain(previous,new):
    return (all(new[g]['mae']<=previous[g]['mae'] and new[g]['p90']<=previous[g]['p90'] for g in (*GAUGES,'gap'))
            and all(new[g]['strict_hits']>=previous[g]['strict_hits'] for g in GAUGES))


def canonical(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('root','previous','entries'):
        ap.add_argument(name,type=Path)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    if a.root.resolve().is_relative_to(HERE.parents[1]):
        ap.error('계수·대상별 자료는 비공개 경로에 둡니다')
    with (a.root/'anchor-strict.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        run(a)


def run(a):
    previous=a.previous
    teachers=previous.parent
    ident=json.loads((teachers/'identity.json').read_text())
    original=json.loads((previous/'result.json').read_text())
    if original['teacher_identity']!=teachers.name or original['identity']!=previous.name:
        raise ValueError('동결 전 모델 정보 불일치')
    root=a.root
    if ident['split']!=sha(root/'splits.tsv') or ident['native']!=sha(root/'native.tsv'):
        raise ValueError('동결 원곡군·네이티브 특성과 다릅니다')
    split={r['md5']:r for r in records(root/'splits.tsv')}
    with np.load(root/'nested-s/final.npz',allow_pickle=False) as f:
        md=f['md5']
        family=f['family']
    lookup={k:i for i,k in enumerate(md)}
    y=targets(a.entries,md,split)
    raw={r['md5']:r for r in records(root/'native.tsv')}
    tags=[r+str(i) for r in REPS for i in range(4)]+['final0']
    s_files={tag:root/'nested-s'/('final.npz' if tag=='final0' else tag+'.npz') for tag in tags}
    stages={tag:sha(s_files[tag]) for tag in tags}
    training_priors={tag+'-'+g:sha(previous/(tag+'-'+g+'-adapter.npz')) for tag in tags for g in GAUGES}
    source=dict(script=sha(Path(__file__)),cpp=sha(HERE/'anchor_native.cpp'),measurement=sha(HERE/'anchor_native.py'),
                previous=original['identity'],teachers={tag:sha(teachers/(tag+'-teachers.npz')) for tag in tags},
                s=stages,priors=training_priors,entries=sha(a.entries),weight=WEIGHT,width=WIDTH,epsilon=EPSILON,ridge=RIDGE)
    job=root/'anchor-strict'/canonical(source)
    job.mkdir(exist_ok=True,parents=True)
    write_json(job/'identity.json',source)
    report=dict(identity=job.name,development_posthoc=True,teacher_refits=0,s_refits=0,hypotheses=1,heldout_predictions=0,
                matched_fits=18,candidate_fits=18,optimizer_starts=72,partitions={},passed=True,
                native=dict(sample_rule='각 바깥 분할 MD5 정렬 앞 16개, 양 게이지',chart_gauges=0,
                            raw_max={k:0. for k in FIELDS},display_mismatches=0))
    all_preds={r:np.full((len(y),2,4),np.nan) for r in REPS}
    counts={r:np.zeros(len(y),int) for r in REPS}
    winner=[0,0]
    with tempfile.TemporaryDirectory() as tmp:
        exe=Path(tmp)/'native'
        subprocess.run(['c++','-O2','-ffp-contract=off','-std=c++17',str(HERE/'anchor_native.cpp'),'-o',str(exe)],check=True)
        for tag in tags:
            rep=tag[:-1]
            with np.load(s_files[tag],allow_pickle=False) as s:
                key=s['md5']
                ids=np.array([lookup[k] for k in key])
                base=s['base']
                tr,va,inner=s['train'],s['val'],s['inner']
                assert np.array_equal(s['family'],family[ids]) and not (set(family[ids][tr])&set(family[ids][va]))
            with np.load(teachers/(tag+'-teachers.npz'),allow_pickle=False) as t:
                idx={split[k]['chart_alias']:i for i,k in enumerate(t['md5'])}
                ti=np.array([idx[split[k]['chart_alias']] for k in key])
                if any(not np.array_equal(arr,t[k][ti]) for k,arr in [('train',tr),('val',va),('inner',inner)]):
                    raise ValueError('S·외부 예측 내부 분할 불일치')
                h=t['pred'][ti]
            if tag!='final0':
                counts[rep][ids[va]]+=1
            for j,g in enumerate(GAUGES):
                with np.load(previous/(tag+'-'+g+'-adapter.npz'),allow_pickle=False) as old:
                    fixed={k:old[k] for k in ('smean','ssd','remove','mean','sd')}
                    prior=[old['matched'],old['adjusted']]
                    assert str(old['base_sha'])==stages[tag] and str(old['teacher_sha'])==source['teachers'][tag]
                simple=np.column_stack((np.ones(len(ids)),(base[:,j]-fixed['smean'])/fixed['ssd']))
                full=np.column_stack((simple,(h[:,j]-simple@fixed['remove']-fixed['mean'])/fixed['sd']))
                valid=np.isfinite(full).all(axis=1)
                fit_rows=tr & valid & np.isfinite(y[ids,j])
                test=va & valid
                dest=job/(tag+'-'+g+'-adapter.npz')
                if not dest.exists():
                    coefs=[];loss=[];start=[]
                    for design,origin in zip((simple,full),prior):
                        x,obj,which=fit(design[fit_rows],y[ids[fit_rows],j],base[fit_rows,j],family[ids[fit_rows]],origin)
                        coefs.append(x);loss.append(obj);start.append(which)
                    put_npz(dest,**fixed,matched=coefs[0],adjusted=coefs[1],loss=loss,start=start)
                with np.load(dest,allow_pickle=False) as saved:
                    matched,adjusted=saved['matched'],saved['adjusted']
                    assert np.array_equal(saved['start'],np.argmin(saved['loss'],axis=1))
                    for index in saved['start']: winner[index]+=1
                if tag=='final0':
                    continue
                # 순서 S, 지난 외부 Huber, 이번 자체 보정, 이번 외부 보정.
                vals=np.column_stack((base[:,j],base[:,j]+full@prior[1],base[:,j]+simple@matched,base[:,j]+full@adjusted))
                all_preds[rep][ids[test],j]=vals[test]
                sample=np.flatnonzero(test)
                sample=sample[np.argsort(key[sample])[:16]]
                native_keys=[ident['physics'],['gauge_gain' if j==0 else 'gauge_poor']]
                raw_rows=[raw[k] for k in key[sample]]
                inp=np.array([[float(row[column]) for cols in native_keys for column in cols] for row in raw_rows])
                got,cents=invoke(exe,teachers/(tag+'-outer-'+g+'.npz'),dest,base[sample,j],inp,j)
                expect=np.column_stack((h[sample,j],vals[sample,2:]))
                for k,n in enumerate(FIELDS):
                    report['native']['raw_max'][n]=max(report['native']['raw_max'][n],float(abs(got[:,k]-expect[:,k]).max()))
                report['native']['display_mismatches']+=int((cents!=rounded(expect)).sum())
                report['native']['chart_gauges']+=len(sample)
    if max(report['native']['raw_max'].values())>1e-8 or report['native']['display_mismatches']:
        raise ValueError('동결 C++/Python 수치 차이')
    report['winning_starts']=dict(zero=winner[0],prior_huber=winner[1])
    for rep,scores in all_preds.items():
        if not (counts[rep]==1).all():raise ValueError('외부 평가 중복·누락')
        metrics={t:lamps.score(y,scores[:,:,i]) for i,t in enumerate(('S','prior','matched','candidate'))}
        for i,t in [(0,'S'),(1,'candidate')]:
            # 이전 연구의 비교값을 수치 단위에서 재현해 다른 기준을 섞지 않는다.
            name=('S','prior')[i]
            for g in (*GAUGES,'gap'):
                if metrics[name][g]!=original['partitions'][rep]['metrics'][t][g]:
                    raise ValueError('고정 이전 모델 수치 재현 불일치')
        passed={g:lamps.passing(metrics[g],metrics['candidate']) for g in ('S','matched')}
        passed['prior_strengths']=retain(metrics['prior'],metrics['candidate'])
        detail={}
        for j,g in enumerate(GAUGES):
            # bins의 세 모델 표시는 여기에 제공한 S·새 matched·새 후보 순서다.
            detail[g]=bins(y[:,j],scores[:,j][:,[0,2,3]])
        report['partitions'][rep]=dict(oof_charts=len(md),metrics=metrics,bands=detail,passed=passed)
        report['passed'] &= all(passed.values())
        put_npz(job/(rep+'-oof.npz'),md5=md,scores=scores)
    write_json(job/'result.json',report)
    if a.public:
        if a.public.exists() and json.loads(a.public.read_text())!=report:raise ValueError('이전 집계와 다릅니다')
        write_json(a.public,report)
    print(job,report['passed'],report['native'])


if __name__=='__main__':
    os.umask(0o077)
    main()
