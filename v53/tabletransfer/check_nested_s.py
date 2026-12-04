"""중첩 S NPZ의 독립 분할, 26개 체크포인트 조인, 비훈련 BEST·정답 오염 검산."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

from nested_s import curve, inputs, nested, np


def check(prepared,work):
    root=work/'nested-s'
    manifest=json.loads((root/'manifest.json').read_bytes())
    with (work/'splits.tsv').open() as f:
        roles={r['md5']:r for r in csv.DictReader(f,delimiter='\t')}
    data=inputs(prepared,roles)
    covered={}
    for tag,record in manifest['splits'].items():
        path=root/(tag+'.npz')
        if curve.digest(path)!=record['sha256']: raise ValueError('중첩 NPZ 해시 '+tag)
        with np.load(path,allow_pickle=False) as archive:
            md,fam,base=archive['md5'],archive['family'],archive['base']
            train,val,inner=archive['train'],archive['val'],archive['inner']
            exact=np.array([roles[k]['family'] for k in md])
            if (not np.array_equal(md,data['md']) or not np.array_equal(fam,exact)
                or any(roles[k]['role']!='historical_train' for k in md)
                or set(fam[train])&set(fam[val])): raise ValueError('외부 원곡군')
            if tag=='final':
                expected_val=np.zeros(len(md),bool); key='final0'
            else:
                rep,k=tag[:-1],int(tag[-1])
                expected_val=np.array([int(hashlib.sha256(f'table-v1/{rep}/{f}'.encode()).hexdigest()[:8],16)%4==k for f in fam])
                covered.setdefault(rep,np.zeros(len(md),int))
                covered[rep]+=val
                key=tag
            if not np.array_equal(val,expected_val) or not np.array_equal(train,~val):
                raise ValueError('외부 해시 '+tag)
            expected_inner=np.array([int(hashlib.sha256(f'table-adapter-v1/{key}/{f}'.encode()).hexdigest()[:16],16)%2 for f in fam])
            if not np.array_equal(inner,np.where(train,expected_inner,-1)): raise ValueError('안쪽 해시 '+tag)
            for i in range(2):
                mask=inner==i
                if set(fam[mask])&set(fam[train&~mask]): raise ValueError('안쪽 원곡군')
                with np.load(root/'checkpoints'/(tag+f'-inner{i}.npz')) as z:
                    if not np.array_equal(z['predict'],base[mask]): raise ValueError('안쪽 OOF 출력')
            if val.any():
                with np.load(root/'checkpoints'/(tag+'-outer.npz')) as z:
                    if not np.array_equal(z['predict'],base[val]): raise ValueError('외부 검증 출력')
    if not all(np.all(count==1) for count in covered.values()): raise ValueError('외부 OOF 전체 범위')
    with np.load(root/'select0.npz') as z:
        train=z['inner']==1
        valid=z['inner']==0
        reference=z['base'][valid]
    # 변경 내용을 전달하되 원본 파일이나 기존 비공개 체크포인트는 수정하지 않는다.
    obs=list(curve.joined(data))
    outside=~train[obs[1]]
    obs[0][outside]=70000
    obs[2][outside]=5
    data['Y'][~train]=[1e5,-1e6]
    data['pop'][~train]=0
    refs=curve.official_entries(prepared/'entries.json')
    for md in data['md'][~train]:
        refs[md]={'chartDiscrimination':1e8,'clearDifficulty':{'easy':-1e6,'hard':1e7}}
    mats=[(curve.design(data,j,curve.MODEL),curve.design(data,j,curve.Spec('none'))) for j in (0,1)]
    got=nested.predict(data,mats,obs,refs,train,valid)
    if not np.array_equal(got,reference): raise ValueError('비훈련 정보 교체 결과 불일치')
    return dict(split_files=len(manifest['splits']),checkpoints=len(list((root/'checkpoints').glob('*.npz'))),
                complete_outer_partitions=len(covered),poison_tag='select0-inner0',
                altered_nontraining_best_rows=int(outside.sum()),compared_predictions=len(got),
                max_abs_delta=float(np.max(abs(got-reference))))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('prepared',type=Path);p.add_argument('work',type=Path)
    args=p.parse_args()
    prepared,work=args.prepared.resolve(),args.work.resolve()
    os.chdir(prepared)
    print(json.dumps(check(prepared,work),sort_keys=True,indent=2))
