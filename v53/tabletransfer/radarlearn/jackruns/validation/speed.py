"""실제 입력 시각을 바꿔 동결 JACK을 직접 재계산하고 기존 합성 468쌍을 검증한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import numpy as np

from raw_cache import ORDERS, rows


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def legacy_charts(folder):
    fingering=Path(__file__).resolve().parents[4]/'fingering'
    sys.path.insert(0,str(fingering))
    from layout_controls import patterns, speeds, synthetic_charts
    names=folder/'named'
    paths=folder/'charts'
    names.mkdir(exist_ok=True,parents=True)
    paths.mkdir(exist_ok=True)
    index={}
    for chart in synthetic_charts(names,speeds):
        raw=chart.read_bytes()
        digest=hashlib.md5(raw).hexdigest()
        p=paths/(digest+'.bms')
        if not p.exists():
            p.write_bytes(raw)
        pattern,bpm=chart.stem.rsplit('_',1)
        index[(pattern,int(bpm))]=digest
    return index,list(patterns),speeds


def get_raw(probe, paths):
    txt=subprocess.check_output([probe,'six'],input=''.join(str(p)+'\n' for p in paths),text=True)
    out={}
    for r in csv.DictReader(io.StringIO(txt),delimiter='\t'):
        out.setdefault(r['md5'],[]).append([float(r[c]) for c in ('slow','base','fast')])
    return {k:np.array(v) for k,v in out.items()}


def compare(arr):
    diff=np.diff(arr,axis=2)
    return dict(charts=len(arr),pairs=int(diff.size),decreases=int((diff<0).sum()),equal=int((diff==0).sum()),
                minimum=float(diff.min()),maximum=float(diff.max()))


def speed(p,prior_only):
    work=p/'jackruns-20261204'
    folder=work/'validation'
    db=sqlite3.connect(folder/'speed.sqlite3')
    db.execute('CREATE TABLE IF NOT EXISTS sweep (version TEXT, md5 TEXT, scores TEXT, PRIMARY KEY(version,md5))')
    executable=folder/'sweep'
    coef=work/'model/coefficients.tsv'
    stamp=checksum(executable)+'/'+checksum(coef)
    done={r[0]:np.fromstring(r[1],sep='\t') for r in db.execute('SELECT md5,scores FROM sweep WHERE version=?',(stamp,))}
    with np.load(p/'radarlearn-20261204/returns/real.npz') as src:
        old={k:v for k,v in zip(src['md5'].tolist(),src['speed'][:,:,:,0],strict=True) if np.isfinite(v).all()}
        originals=set(src['md5'].tolist())
    paths={}
    for root in ('tabletransfer/charts','identifiability-sources/charts','identifiability-sources/external'):
        for f in (p/root).glob('*.bms'):
            if f.stem in originals:
                paths.setdefault(f.stem,f)
    extdir=p/'radarlearn-20261204/data/external'
    new={r['md5']:extdir/r['bms'] for r in rows(extdir/'physical-relative.tsv')}
    paths.update(new)
    controls={q.stem:q for q in (folder/'controls/charts').glob('*.bms')}
    paths.update(controls)
    lmap,patterns,bpms=legacy_charts(folder/'legacy')
    paths.update({k:folder/'legacy/charts'/(k+'.bms') for k in lmap.values()})
    raw={**old}
    if not prior_only:
        with np.load(folder/'s-raw.npz') as src:
            raw.update(zip(src['md5'].tolist(),src['jack'],strict=True))
    keys=sorted(set(old) if prior_only else set(paths))
    for i in range(0,len(keys),32):
        run=[k for k in keys[i:i+32] if k not in done]
        if not run:
            continue
        for k in run:
            if hashlib.md5(paths[k].read_bytes()).hexdigest()!=k:
                raise ValueError('원본 MD5 오류')
        need=[paths[k] for k in run if k not in raw]
        if need:
            raw.update(get_raw(folder/'raw',need))
        body=''.join(str(paths[k])+'\t'+' '.join(str(v) for v in raw[k].flat)+'\n' for k in run)
        packet=subprocess.check_output([executable,coef],input=body,text=True)
        lookup=dict(x.split('\t',1) for x in packet.splitlines())
        assert set(lookup)==set(run)
        for k,line in lookup.items():
            values=np.fromstring(line,sep='\t')
            assert len(values)==21 and np.isfinite(values).all()
            done[k]=values
            db.execute('INSERT INTO sweep VALUES (?,?,?)',(stamp,k,line))
        db.commit()
    if prior_only:
        print('기존 S 원시 시계',len(keys),'개 직접 검산 저장')
        return
    native={r['md5']:float(r['JACK']) for src in ('predictions.tsv','external-predictions.tsv')
            for r in rows(work/'model'/src)}
    groups={}
    for kind,ids in dict(native=originals,external=set(new),synthetic=set(controls)).items():
        kk=sorted(ids)
        all_rows=np.array([done[k] for k in kk])
        scores=all_rows[:,:18].reshape(-1,6,3)
        out=compare(scores)
        out.update(changed_classifications=int(all_rows[:,18].sum()),
                   max_scaled_price_feature_error=float(all_rows[:,19].max()),
                   max_price_error_against_scaling=float(all_rows[:,20].max()))
        if kind!='synthetic':
            out['max_native_cpp_frozen_difference']=max(abs(done[k][1]-native[k]) for k in kk)
        groups[kind]=out
    deltas=[]
    for pattern in patterns:
        center=np.array([done[lmap[(pattern,b)]][:18].reshape(6,3)[:,1] for b in bpms])
        deltas.extend(np.diff(center,axis=0).flatten())
    groups['legacy']={'patterns':len(patterns),'tempos':bpms,'layouts':len(ORDERS),'pairs':len(deltas),
                      'decreases':sum(int(v<0) for v in deltas),'equal':sum(int(v==0) for v in deltas),
                      'minimum':float(min(deltas))}
    assert len(deltas)==468
    obj={'weights_sha256':checksum(coef),'sweep_binary_sha256':checksum(executable),'results':groups}
    (folder/'speed.json').write_text(json.dumps(obj,indent=2)+'\n')
    print(json.dumps(obj,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    parser.add_argument('--prior-only',action='store_true')
    args=parser.parse_args()
    speed(args.private.resolve(),args.prior_only)
