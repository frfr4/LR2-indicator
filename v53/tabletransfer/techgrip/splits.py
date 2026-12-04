"""과거 판정군·새 30의 연결 원곡군을 계수 및 절대 눈금 개발에서 제외한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'fingering'))
from radar_s import PRIMARY, panels, trainset


def read(path, delimiter='\t', encoding='utf-8'):
    with path.open(encoding=encoding) as f:
        return list(csv.DictReader(f,delimiter=delimiter))


def grouped(keys, old_families, table):
    # Keep the lexically first MD5 as the stable component identifier.
    parents={k:k for k in table}
    if not set(keys)<=set(parents):
        raise ValueError('원곡군 표에 없는 카탈로그')
    def root(k):
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    def connect(pairs):
        first={}
        for key,tag in pairs:
            left,right=root(key),root(first.setdefault(tag,key))
            parents[max(left,right)]=min(left,right)
    connect(zip(keys,old_families,strict=True))
    connect(table.items())
    return {k:root(k) for k in parents}


def build(private, destination):
    os.chdir(private/'repro/run')
    table = {r['md5']:r['family'] for r in read(private/'tabletransfer/splits.tsv')}
    blind = {r['MD5'] for r in read(HERE.parent/'blind30/v53s.csv',',','utf-8-sig')}
    with np.load('s_inputs.npz') as d:
        study,ids,solo,legacy,y = trainset(d)
        md,easydev = (d[k] for k in ('md','dev'))
    names=('notes','tech','delay','jack','chord','stamina','scratch','soflan')
    native_path=private/'tabletransfer/native.tsv'
    native_sha=hashlib.sha256(native_path.read_bytes()).hexdigest()
    expected=json.loads((HERE.parent/'native/inventory.json').read_bytes())['native_sha256']
    if native_sha!=expected:
        raise ValueError('실제 원속 v53S 원본 표 불일치')
    with native_path.open() as f:
        by_md={r['md5']:[float(r['axis_'+a]) for a in names] for r in csv.DictReader(f,delimiter='\t')}
    x=np.asarray([by_md[k] for k in md])
    families = grouped(study.keys,study.c.family,table)
    timed = np.asarray([families[k] for k in md])
    all_family = np.asarray([families[k] for k in study.keys])
    arm, mentions = panels(study)
    prior_review = study.p.any(1) | study.s.any(1)
    # All specialist registrations, including those without full timestamps.
    fixed428 = np.isfinite(y)&~legacy
    block_mask = study.tags.any(1) | prior_review | arm
    block = {families[k] for k in blind} | set(all_family[block_mask]) | set(timed[fixed428])
    train = easydev & (study.c.split[ids]=='development') & ~np.isin(timed,list(block)) & np.isfinite(study.hard[ids])
    weak = train & (x.argmax(1)==1)
    special = solo[ids]
    assert train.any() and not (set(timed[train])&block)
    assert (fixed428.sum(),special.sum(),arm[ids].sum())==(428,363,397)
    fold=[int(hashlib.sha256(('techgrip-v1/'+f).encode()).hexdigest()[:8],16)%5 for f in timed]
    n=len(md)
    cols = dict(md5=md,family=timed,fold=fold,train=train,weak_tech=weak,
                held=fixed428,special=special,arm=arm[ids],user=prior_review[ids],blind30=np.isin(md,list(blind)),
                blind30_family=np.isin(timed,[families[k] for k in blind]),blocked=np.isin(timed,list(block)),
                specialist=study.tags[ids].any(1),specialist_tech=study.tags[ids,1],mention_tech=mentions[ids,1],
                user_tech=study.p[ids,1],old_dev=legacy,
                abs_target_hard=study.hard[ids],published_ruler=y)
    for j in range(6):
        for name,m in [('tag',study.tags),('primary',study.p),('secondary',study.s)]:
            cols[f'{name}{j}']=m[ids,j]
    for j in range(8): cols[f's{j}']=x[:,j]
    destination.mkdir(parents=True,exist_ok=True)
    with (destination/'splits.tmp').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(cols)
        for i in range(n):
            w.writerow([int(v[i]) if isinstance(v[i],np.bool_) else v[i] for v in cols.values()])
    (destination/'splits.tmp').replace(destination/'splits.tsv')
    return dict(native_sha256=native_sha,rows=n,groups=int(len(set(timed))),blind_groups=len({families[k] for k in blind}),
                blind_timed_exact=int(cols['blind30'].sum()),blind_timed_family=int(cols['blind30_family'].sum()),
                train=int(train.sum()),train_groups=len(set(timed[train])),weak=int(weak.sum()),weak_groups=len(set(timed[weak])),
                train_mention_tech=int(mentions[ids,1][train].sum()),train_registration_tech=int(study.tags[ids,1][train].sum()),
                train_weak_mention_tech=int(mentions[ids,1][weak].sum()),
                masks_sha256=hashlib.sha256((destination/'splits.tsv').read_bytes()).hexdigest())


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('destination',type=Path)
    a=p.parse_args()
    dest=a.destination.resolve()
    out=build(a.private.resolve(),dest)
    (dest/'split-summary.json').write_text(json.dumps(out,indent=2)+'\n')
    print(out)
