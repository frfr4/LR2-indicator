"""보호된 라벨 폴더를 읽지 않고 허용 역할의 주석·공개 HARD와 무정답 동작을 연결한다."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess

import numpy as np

HERE=Path(__file__).resolve().parent
AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
NATIVE=('notes','tech','delay','jack','chord','stamina','scratch','soflan')


def read(path):
    with path.open() as f: return list(csv.DictReader(f,delimiter='\t'))


def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def write(path,data):
    tmp=path.with_suffix('.partial')
    tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
    tmp.replace(path)


def motions(path,ids,width,empty=False):
    a={r[0]:list(map(float,r[1:])) for r in (line.split() for line in path.read_text().splitlines())}
    if not set(a)<=set(ids) or not empty and len(a)!=len(ids): raise ValueError(path)
    x=np.array([a.get(k,[np.nan]*width) for k in ids])
    assert x.shape==(len(ids),width) and not np.isinf(x).any()
    return x


def raw_speeds(private,ids,base):
    archive=private/'tabletransfer/speed'
    key=json.loads((archive/'result.json').read_bytes())['checkpoint']
    with sqlite3.connect((archive/(key+'.sqlite')).as_uri()+'?mode=ro',uri=True) as db:
        data={k:np.array(line.split('\t')[3:9],float).reshape(3,2) for k,line in db.execute('select md,line from done')}
    outside=set(ids)-data.keys()
    if outside:
        src=HERE.parents[2]/'rounds/results/speed_input.tsv.gz'
        with gzip.open(src,'rt') as f: historic={r[0]:r[1:] for line in f if (r:=line.split())[0] in outside}
        names=sorted(outside)
        if set(historic)!=outside:raise ValueError('미확인 원속 S 표')
        raw=np.array([historic[k] for k in names],float).reshape(-1,2)
        text=''.join(f'{x:.17g} {y:.17g}\n' for x,y in raw)
        out=subprocess.check_output([private/'axisroles/probe','scale'],input=text,text=True)
        scaled=np.fromstring(out,sep=' ').reshape(-1,3,2)
        data.update(zip(names,scaled))
    speed=np.array([data[k] for k in ids])
    np.testing.assert_allclose(speed[:,1],base[:,3:5],rtol=0,atol=.005001)
    return speed


def load(private,role_labels):
    root=private/'radarlearn-20261204'
    own=root/'multiaxis'
    catalog=read(root/'data/charts.tsv')
    ids=[r['md5'] for r in catalog]
    if ids!=sorted(set(ids)):raise ValueError('중복 MD5')
    ix={k:i for i,k in enumerate(ids)}
    native_path=private/'tabletransfer/native.tsv'
    if sha(native_path)!=json.loads((HERE.parents[1]/'native/inventory.json').read_bytes())['native_sha256']:
        raise ValueError('제품 S가 변경됨')
    native={r['md5']:[float(r['axis_'+a]) for a in NATIVE] for r in read(native_path)}
    base=np.array([native[k] for k in ids])
    speed=raw_speeds(private,ids,base)
    base[:,3:5]=speed[:,1]
    work=motions(own/'features.tsv',ids,15).reshape(-1,5,3)
    pair=motions(own/'pairs.tsv',ids,30,empty=True).reshape(-1,5,2,3)
    fam=np.array([r['family'] for r in catalog])
    role=np.array([r['role'] for r in catalog])
    split=np.array([int(hashlib.sha256(('radar-multiaxis-v1/'+k).encode()).hexdigest()[:8],16)%3 for k in fam])
    hard=np.full(len(ids),np.nan)
    # One label per chart and axis; a second source increases provenance, not sample weight.
    labels=np.zeros((len(ids),8),int)
    assert set(role_labels)<=set(('train','select'))
    for arm in role_labels:
        for r in read(root/'data'/arm/'labels.tsv'):
            j=ix[r['md5']]
            if role[j]!=arm:raise ValueError('주석 역할 불일치')
            strength={'mention':1,'positive':2,'primary':3}.get(r['evidence'],0)
            if r['axis'] in AXES and strength:
                a=AXES.index(r['axis'])
                labels[j,a]=max(labels[j,a],strength)
        for r in read(root/'data'/arm/'hard.tsv'):
            j=ix[r['md5']]
            if role[j]!=arm:raise ValueError('공개 HARD 역할 불일치')
            hard[j]=float(r['hard'])
    return dict(md=np.asarray(ids),family=fam,role=role,fold=split,hard=hard,label=labels,
                base=base,work=work,pair=pair,speeds=speed)


def hashes(private):
    root=private/'radarlearn-20261204'
    files=[root/'data/charts.tsv',*(root/'data'/r/f for r in ('train','select') for f in ('hard.tsv','labels.tsv')),
           *(root/'multiaxis'/f for f in ('features.tsv','pairs.tsv')),
           *(HERE/f for f in ('data.py','model.py','train.py','motion.hpp','probe.cpp','protocol.md'))]
    return {str(p.relative_to(root) if p.is_relative_to(root) else p.name):sha(p) for p in files}
