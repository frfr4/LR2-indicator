"""4표 결합 원곡군의 historical_train만으로 S·BEST·보조 정답을 중첩 재적합한다."""
import argparse
import csv
import fcntl
import inspect
import json
import os
from pathlib import Path
import sys

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'

import numpy as np
import learn as table
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'pairloss'))
import nested_baseline as nested
curve=nested.curve


def inputs(prepared, groups):
    # nested.read's original matrix layout, with the new family/role filter
    # applied BEFORE selecting any target, BEST or auxiliary arrays.
    with np.load(prepared/'s_inputs.npz',allow_pickle=False) as z:
        keys,dev,fold,old_family=z['md'],z['dev'],z['fold'],z['family']
        mask=np.array([groups[k]['role']=='historical_train' for k in keys])
        old=dev&(fold!=4)
        if (len(keys)!=2835 or old.sum()!=1640 or mask.sum()!=1568 or np.any(mask&~old)
                or set(old_family[mask])&set(old_family[~mask])):
            raise ValueError('허용된 구 S 입력 집합 불일치')
        d={k:z[k][mask] for k in ('md','Y','pop','hand','sequence')}
        d.update(Z=z['Z'][:,mask],F=z['F'][:,mask],m=z['m'],declared_total=z['L'][mask,34])
    d['family']=np.array([groups[k]['family'] for k in d['md']])
    allowed=set(d['family'])
    blocked={r['family'] for r in groups.values() if r['role']!='historical_train'}
    aliases={groups[k]['chart_alias'] for k in d['md']}
    if allowed&blocked or len(allowed)!=1071 or len(aliases)!=len(d['md']):
        raise ValueError('보호 원곡 중복 또는 동등 차분 중복')
    return d


def inner_fold(family, tag):
    return np.array([int(nested.sha(('table-adapter-v1/'+tag+'/'+k).encode())[:16],16)%2
                     for k in family],dtype=np.int8)


def execute(prepared,work):
    root=work/'nested-s'
    (root/'checkpoints').mkdir(exist_ok=True)
    with (work/'splits.tsv').open() as f:
        groups={r['md5']:r for r in csv.DictReader(f,delimiter='\t')}
    d=inputs(prepared,groups)
    md,family=d['md'],d['family']
    provenance=nested.fingerprint(prepared)
    # The immutable outer-fold function is used, not the evolving table learner.
    sources=provenance['sources']
    sources.pop('v53/tabletransfer/learn.py',None)
    sources['v53/tabletransfer/learn.py#split_fold']=nested.sha(inspect.getsource(table.split_fold).encode())
    sources['v53/tabletransfer/nested_s.py']=curve.digest(Path(__file__))
    sources['v53/pairloss/nested_baseline.py']=curve.digest(Path(nested.__file__))
    provenance.update(inner_groups=2,allowed_rows=len(md),families=len(set(family)),
                      reserved='all roles except original historical_train',
                      splits_sha256=curve.digest(work/'splits.tsv'),md_sha256=nested.sha(md.tobytes()),
                      outer_reps=['select','confirm'],final_inner_hash_tag='final0')
    raw=nested.canonical(provenance); signature=nested.sha(raw)
    manifest=root/'provenance.json'
    if manifest.exists() and manifest.read_bytes()!=raw:
        raise ValueError('재개 중 소스/분할/자료 지문이 달라졌습니다.')
    if not manifest.exists(): nested.atomic(manifest,lambda f:f.write(raw))
    obs=curve.joined(d)
    if not np.all((obs[1]>=0)&(obs[1]<len(md))): raise ValueError('허용 밖 BEST')
    set_md=set(md.tolist())
    refs={k:r for k,r in curve.official_entries(prepared/'entries.json').items() if k in set_md}
    matrices=[(curve.design(d,j,curve.MODEL),curve.design(d,j,curve.Spec('none'))) for j in (0,1)]
    splits=[]
    for rep in ('select','confirm'):
        folds=table.split_fold(family,rep)
        for k in range(4):
            splits.append((rep+str(k),folds!=k,folds==k))
    splits.append(('final',np.ones(len(md),bool),np.zeros(len(md),bool)))
    info={}
    for tag,tr,va in splits:
        hash_tag='final0' if tag=='final' else tag
        inside=inner_fold(family,hash_tag)
        inner=np.where(tr,inside,-1).astype(np.int8)
        pred=np.full((len(md),2),np.nan)
        def fit(label,train,valid,poison=False):
            return nested.checked_fit(root/'checkpoints',label,signature,d,matrices,obs,refs,train,valid,poison)
        for i in range(2):
            fit_mask=tr&(inner!=i)
            valid=tr&(inner==i)
            if np.any(fit_mask&va) or set(family[fit_mask])&set(family[valid|va]):
                raise ValueError('내부 훈련과 외부·내부 검증 곡군 중복')
            pred[valid]=fit(f'{tag}-inner{i}',fit_mask,valid,poison=tag=='select0' and i==0)
        if va.any():
            pred[va]=fit(tag+'-outer',tr,va)
        if not np.isfinite(pred).all() or np.any(tr==va): raise ValueError('OOF 범위 오류')
        arrays=dict(md5=md,family=family,base=pred,train=tr,val=va,inner=inner,signature=signature,
                    hash_tag=hash_tag)
        path=root/(tag+'.npz')
        if path.exists():
            with np.load(path,allow_pickle=False) as old:
                if any(not np.array_equal(old[k],v) for k,v in arrays.items()): raise ValueError(tag+' 재개 불일치')
        else:
            nested.atomic(path,lambda f:np.savez(f,**arrays))
        info[tag]=dict(train=int(tr.sum()),val=int(va.sum()),train_families=len(set(family[tr])),
                       val_families=len(set(family[va])),inner_train_first=int((inner==0).sum()),
                       inner_train_second=int((inner==1).sum()),sha256=curve.digest(path))
        print(tag,info[tag],flush=True)
    report=dict(signature=signature,scope='original historical_train only',charts=len(md),
                families=len(set(family)),best_rows=len(obs[1]),official_easy=int(np.isfinite(d['Y'][:,0]).sum()),
                official_hard=int(np.isfinite(d['Y'][:,1]).sum()),nested_refits=26,target_poison_replays=1,
                splits=info)
    nested.atomic(root/'manifest.json',lambda f:f.write(nested.canonical(report)))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('prepared',type=Path);p.add_argument('work',type=Path)
    args=p.parse_args()
    prepared,work=args.prepared.resolve(),args.work.resolve()
    if work.is_relative_to(HERE.parents[1]): p.error('개인 출력 경로가 필요합니다')
    (work/'nested-s').mkdir(mode=0o700,exist_ok=True)
    os.chdir(prepared)
    with (work/'nested-s/.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX);execute(prepared,work)
