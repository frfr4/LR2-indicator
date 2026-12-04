"""원곡군 중첩 OOF에서 두 외부 모델이 설명하는 S의 잔여 오차를 직접 적합한다."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path

for env in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[env]='1'
import numpy as np
from scipy.linalg import solve

import lamp_intervals as lamps
import multitask as mt
from learn import ALLOWED,put_npz,resolve,sha,split_fold,weights,write_json

HERE=Path(__file__).resolve().parent
SPLIT='8923b842083cbe1b720606ddff0d006c87eab2faa5e63177c62eea57a465f611'
NATIVE='0f3c512166e7b4f457c8b049a2d7ec3986282fdd907c17190ce03fa88494391d'
REPS=('select','confirm')
GAUGES=('easy','hard')
SOURCES=('komasan','walkure2020')
TEACHER_RIDGE=.0075
ADAPTER_RIDGE=1.


def divide(family,tag):
    return np.array([int(hashlib.sha256(('table-adapter-v1/'+tag+'/'+f).encode()).hexdigest()[:16],16)%2 for f in family])


def segments(family,tag):
    test=np.zeros(len(family),bool) if tag.startswith('final') else split_fold(family,tag[:-1])==int(tag[-1])
    group=divide(family,tag)
    train=~test
    return train,test,np.where(train,group,-1)


def constants(path):
    return hashlib.sha256(json.dumps(path,sort_keys=True).encode()).hexdigest()


def inputs(root):
    if sha(root/'splits.tsv')!=SPLIT or sha(root/'native.tsv')!=NATIVE:
        raise ValueError('분할 또는 원본 계산 지문 불일치')
    md,fam,roles,split,all_alias,rows=resolve(root)
    keep=np.isin(roles,list(ALLOWED))
    if set(fam[keep]) & set(fam[~keep]):
        raise ValueError('보호 곡군 편입')
    ids=np.flatnonzero(keep)
    order={i:j for j,i in enumerate(ids)}
    alias={key:order[i] for key,i in all_alias.items() if i in order}
    x,avail,cols=lamps.physical([rows[i] for i in ids])
    _,bounds,_=lamps.labels([],root/'komasan',alias,len(ids))
    past,_=lamps.old_points(root/'topcheck',alias,len(ids))
    valid=np.isfinite(bounds).all(axis=2)
    koma=np.full((len(ids),2),np.nan)
    koma[valid]=bounds[valid].mean(axis=1)
    targets=np.stack((koma,past[:,:,0]),axis=2)
    targets[~avail,0]=np.nan
    return md[ids],fam[ids],alias,x,avail,targets,cols


def teacher_fit(x,fam,external,tr,query):
    z,scale=mt.design(x,tr,fam)
    g,rhs,center,mean,sd,counts=mt.stats(z,external.T,fam,tr)
    coeff=np.vstack([solve(gram+TEACHER_RIDGE*np.eye(len(b)),b,assume_a='pos')
                     for gram,b in zip(g,rhs)])
    out=np.column_stack([(z[query]-center[t])@coeff[t]*sd[t]+mean[t] for t in range(2)])
    saved=dict(**scale,coef=coeff,center=center,response_mean=mean,response_sd=sd,counts=counts)
    return out,saved


def teacher_stage(root,out,tag,md,family,xs,avail,targets):
    tr,val,group=segments(family,tag)
    path=out/(tag+'-teachers.npz')
    if path.exists():
        with np.load(path,allow_pickle=False) as f:
            if not np.array_equal(f['md5'],md) or not np.array_equal(f['inner'],group):
                raise ValueError('외부 모델 체크포인트의 분할 불일치')
        return path
    pred=np.full((len(md),2,2),np.nan)
    pieces=[(f'inner{v}',tr & (group!=v), tr & (group==v)) for v in (0,1)]
    pieces.append(('outer',tr,val))
    counts={}
    for name,train,test in pieces:
        if set(family[train])&set(family[test]):
            raise ValueError('외부 모델 적합·예측 곡군 중복')
        for g,gauge in enumerate(GAUGES):
            allowed=avail if g==0 else np.ones(len(md),bool)
            rows=test & allowed
            p,coeff=teacher_fit(xs[g],family,targets[:,g,:],train & allowed,rows)
            pred[rows,g]=p
            counts[name+'_'+gauge]=coeff['counts']
            put_npz(out/(tag+'-'+name+'-'+gauge+'.npz'),**coeff)
    if not np.isfinite(pred[:,1,:]).all() or not np.isfinite(pred[avail,0,:]).all():
        raise ValueError('겹치지 않는 teacher 예측의 누락')
    put_npz(path,md5=md,family=family,train=tr,val=val,inner=group,pred=pred,**counts)
    return path


def residual_design(base,teacher,train,w):
    smean,ssd=mt.scale(base[train],w)
    simple=np.column_stack((np.ones(len(base)),(base-smean)/ssd))
    # 두 source의 공통 S 성분을 제거한 뒤 훈련 OOF에만 맞춘 표준화를 적용한다.
    u=simple[train]
    remove=np.linalg.lstsq(u*np.sqrt(w[:,None]),teacher[train]*np.sqrt(w[:,None]),rcond=None)[0]
    orth=teacher-simple@remove
    mean,sd=mt.scale(orth[train],w)
    full=np.column_stack((simple,(orth-mean)/sd))
    return simple,full,dict(smean=smean,ssd=ssd,remove=remove,mean=mean,sd=sd)


def robust(z,y,w):
    b=np.zeros(z.shape[1])
    eye=ADAPTER_RIDGE*np.eye(len(b))
    for i in range(100):
        influence=w/np.maximum(1.,np.abs(y-z@b))
        new=solve(z.T@(influence[:,None]*z)+eye,z.T@(influence*y),assume_a='pos')
        if abs(new-b).max()<=1e-10:
            return new,i+1
        b=new
    raise ValueError('잔차 Huber 적합 미수렴')


def adapter_stage(tag,base_dir,teacher_file,alias,all_keys,all_families,truth,out):
    """동일 S 분할인지 이름·군집·바깥 마스크·안쪽 마스크까지 대조한다."""
    path=base_dir/(('final' if tag.startswith('final') else tag)+'.npz')
    with np.load(path,allow_pickle=False) as s:
        md=s['md5'].astype(str)
        fam=s['family'].astype(str)
        tr,va,inner,base=[s[k] for k in ('train','val','inner','base')]
    if len(set(md))!=len(md) or any(k not in alias for k in md):
        raise ValueError('보호·미등록 또는 중복 차분이 S에 들어왔습니다')
    ids=np.array([alias[k] for k in md])
    if len(set(ids))!=len(ids) or not np.array_equal(fam,all_families[ids]):
        raise ValueError('같은 별칭 중복 또는 새로운 원곡군 불일치')
    with np.load(teacher_file,allow_pickle=False) as t:
        if not np.array_equal(all_keys,t['md5']) or any(not np.array_equal(v,t[k][ids]) for k,v in [('train',tr),('val',va),('inner',inner)]):
            raise ValueError('S와 외부 모델의 바깥·안쪽 분할 불일치')
        pred=t['pred'][ids]
    if not np.isfinite(base).all() or not np.array_equal(tr|va,np.ones(len(md),bool)) or np.any(tr&va):
        raise ValueError('기준 예측 누락 또는 혼입')
    y=truth[ids]
    values=np.full((len(md),2,3),np.nan)
    info={}
    for j,gauge in enumerate(GAUGES):
        active=np.isfinite(pred[:,j]).all(axis=1)
        train=tr & active & np.isfinite(y[:,j])
        test=va & active
        w=weights(fam[train])
        simple,design,scales=residual_design(base[:,j],pred[:,j],train,w)
        residual=y[train,j]-base[train,j]
        checkpoint=out/(tag+'-'+gauge+'-adapter.npz')
        if not checkpoint.exists():
            bsmall,i=robust(simple[train],residual,w)
            bfull,jj=robust(design[train],residual,w)
            put_npz(checkpoint,**scales,matched=bsmall,adjusted=bfull,steps=[i,jj],base_sha=sha(path),teacher_sha=sha(teacher_file))
        with np.load(checkpoint,allow_pickle=False) as f:
            if str(f['base_sha'])!=sha(path) or str(f['teacher_sha'])!=sha(teacher_file) or any(not np.allclose(f[k],v) for k,v in scales.items()):
                raise ValueError('잔차 중단점 불일치')
            bsmall,bfull=f['matched'],f['adjusted']
        if not np.isfinite(bsmall).all() or not np.isfinite(bfull).all():
            raise ValueError('잔차모형 수치 비정상')
        values[test,j]=np.column_stack((base[test,j],base[test,j]+simple[test]@bsmall,base[test,j]+design[test]@bfull))
        info[gauge]=dict(train_rated=int(train.sum()),train_families=len(set(fam[train])),
                         val_rated=int((test&np.isfinite(y[:,j])).sum()))
    return ids[va],values[va],info


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('stage',choices=['teachers','adapters'])
    ap.add_argument('root',type=Path)
    ap.add_argument('--final-tag',default='final0',choices=['final0'])
    ap.add_argument('--entries',type=Path)
    ap.add_argument('--s-base',type=Path)
    ap.add_argument('--public',type=Path)
    a=ap.parse_args()
    root=a.root.resolve()
    if root.is_relative_to(HERE.parents[1]):
        ap.error('비공개 작업 경로가 필요합니다')
    with (root/'anchor_transfer.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        execute(a,root)


def execute(a,root):
    keys,fam,alias,x,avail,ext,cols=inputs(root)
    ident=dict(self=sha(Path(__file__)),shared=sha(HERE/'multitask.py'),native=NATIVE,split=SPLIT,
               external={p.name:sha(p) for p in [root/'komasan/easy.json',root/'komasan/hard.json',
                         *sorted((root/'topcheck').glob('walkure2020-*.csv'))]},
               physics=cols,final_tag=a.final_tag,numpy=np.__version__,teacher_ridge=TEACHER_RIDGE,adapter_ridge=ADAPTER_RIDGE)
    job=root/'anchor-transfer'/constants(ident)
    job.mkdir(parents=True,exist_ok=True)
    write_json(job/'identity.json',ident)
    tags=[r+str(i) for r in REPS for i in range(4)]+[a.final_tag]
    for tag in tags:
        teacher_stage(root,job,tag,keys,fam,x,avail,ext)
    if a.stage=='teachers':
        print('외부 모델 중첩 적합 완료',job,flush=True)
        return
    if not a.s_base or not a.entries:raise ValueError('중첩 S와 공식 정답이 필요합니다')
    official=json.loads(a.entries.read_text())
    y,_,_=lamps.labels(official,root/'komasan',alias,len(keys))
    y[~avail,0]=np.nan
    # 미리 완성한 외부 모델의 설계, 정규화, 학습에는 이 시점 이전까지 Walkure 현행 값을 읽지 않았다.
    s_paths=[a.s_base/(('final' if k.startswith('final') else k)+'.npz') for k in tags]
    adapter_id=constants(dict(s={p.name:sha(p) for p in s_paths},entries=sha(a.entries),teacher=constants(ident)))
    dst=job/adapter_id
    dst.mkdir(exist_ok=True)
    report=dict(identity=adapter_id,teacher_identity=constants(ident),hypotheses=1,
                teachers=dict(outer=9*2*2,inner=9*2*2*2),adapters=dict(matched=18,with_teachers=18),
                passed=True,protected_forecasts=0,teacher_scope=len(keys),partitions={})
    for rep in REPS:
        seen=np.zeros(len(keys),int)
        p=np.full((len(keys),2,3),np.nan)
        folds={}
        for fold in range(4):
            tag=rep+str(fold)
            ids,values,folds[tag]=adapter_stage(tag,a.s_base,job/(tag+'-teachers.npz'),alias,keys,fam,y,dst)
            seen[ids]+=1
            p[ids]=values
        if np.any(seen>1):
            raise ValueError('바깥 예측 차분 재사용')
        metrics={name:lamps.score(y,p[:,:,j]) for j,name in enumerate(('S','matched','candidate'))}
        gates={name:lamps.passing(metrics[name],metrics['candidate']) for name in ('S','matched')}
        info={}
        for j,g in enumerate(GAUGES):
            use=np.isfinite(y[:,j])&np.isfinite(p[:,j,:]).all(axis=1)
            d=p[use,j,2]-p[use,j,1]
            residual=y[use,j]-p[use,j,1]
            info[g]=dict(families=len(set(fam[use])),mean_absolute_teacher_increment=float(np.abs(d).mean()),
                         teacher_increment_residual_correlation=float(np.corrcoef(d,residual)[0,1]) if np.std(d)>0 and np.std(residual)>0 else None)
        report['partitions'][rep]=dict(oof_charts=int(seen.sum()),folds=folds,metrics=metrics,gates=gates,source_increment=info)
        report['passed'] &= all(gates.values())
        put_npz(dst/(rep+'-oof.npz'),md5=keys[seen>0],scores=p[seen>0])
    _,_,report['final_train']=adapter_stage(a.final_tag,a.s_base,job/(a.final_tag+'-teachers.npz'),alias,keys,fam,y,dst)
    write_json(dst/'result.json',report)
    if a.public:
        if a.public.exists() and json.loads(a.public.read_text())!=report:raise ValueError('기존 공개 산출물과 불일치')
        write_json(a.public,report)
    print(dst,report['passed'])


if __name__=='__main__':
    os.umask(0o077)
    main()
