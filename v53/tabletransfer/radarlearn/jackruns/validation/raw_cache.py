"""이전 6,350 원본의 원시 S 배속을 재사용하고 나머지 차분과 합성을 C++로 계산한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np

ORDERS=('1234567','7654321','1357246','6427531','1324657','7564231')


def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter='\t'))


def collect(p):
    run=p/'jackruns-20261204/validation'
    groups=run/'controls/charts'
    source=p/'radarlearn-20261204/returns/real.npz'
    with np.load(source) as packed:
        md=packed['md5'].tolist()
        archive=packed['speed'][:,:,:,0]
    where={}
    for root in [p/'tabletransfer/charts',p/'identifiability-sources/charts',p/'identifiability-sources/external']:
        for path in root.glob('*.bms'):
            where.setdefault(path.stem,path)
    where={k:where[k] for k in md}
    old={k:i for i,k in enumerate(md) if np.isfinite(archive[i]).all()}
    extdir=p/'radarlearn-20261204/data/external'
    external={r['md5']:extdir/r['bms'] for r in rows(extdir/'physical-relative.tsv')}
    synthetic={r.stem:r for r in groups.glob('*.bms')}
    assert len(old)==6350 and len(where)==6420 and len(external)==768 and not (set(where)&set(external))
    where.update(external);where.update(synthetic)
    # 같은 원본·운지를 재측정해 기존의 보존 정밀도를 유지한다.
    check=sorted(old,key=lambda k:hashlib.sha256(('jackruns-clock/'+k).encode()).digest())[:12]
    needed=sorted(set(where)-set(old)|set(check))
    folder=run/'s-checkpoints'
    folder.mkdir(exist_ok=True)
    probe=run/'raw'
    identity=hashlib.sha256(probe.read_bytes()).hexdigest()
    out={k:archive[i] for k,i in old.items()}
    worst=0.
    reusable={}
    def decode(data):
        result={}
        for j in range(0,len(data),len(ORDERS)):
            section=data[j:j+len(ORDERS)]
            k=section[0]['md5']
            assert all(r['md5']==k for r in section) and [r['order'] for r in section]==list(ORDERS)
            result[k]=np.array([[float(r[key]) for key in ('slow','base','fast')] for r in section])
        return result
    for block in folder.glob('*.tsv'):
        decoded=decode(rows(block))
        name=hashlib.sha256((identity+' '.join(decoded)).encode()).hexdigest()
        if block.stem==name:
            reusable.update(decoded)
    for k in needed:
        if hashlib.md5(where[k].read_bytes()).hexdigest()!=k:
            raise ValueError('원본 MD5 오류')
    missing=[k for k in needed if k not in reusable]
    for i in range(0,len(missing),16):
        keys=missing[i:i+16]
        name=hashlib.sha256((identity+' '.join(keys)).encode()).hexdigest()
        block=folder/(name+'.tsv')
        output=subprocess.check_output([probe,'six'],input=''.join(str(where[k])+'\n' for k in keys),text=True)
        temp=block.with_suffix('.tmp')
        temp.write_text(output)
        temp.replace(block)
        decoded=decode(rows(block))
        if list(decoded)!=keys:
            raise ValueError('S 시계 체크포인트 불일치')
        reusable.update(decoded)
    for k in needed:
        values=reusable[k]
        if k in old:
            worst=max(worst,float(np.abs(values-out[k]).max()))
        else:
            out[k]=values
    if worst>1e-7:
        raise ValueError(('과거 S 원시값과 새 재생 차이',worst))
    keys=sorted(where)
    dest=run/'s-raw.npz'
    tmp=dest.with_suffix('.tmp.npz')
    np.savez(tmp,md5=keys,jack=np.array([out[k] for k in keys]),orders=ORDERS)
    tmp.replace(dest)
    summary=dict(direct_charts=len(needed),prior_used=len(old),prior_rechecked=len(check),
                 max_disagreement=worst,charts=len(where),layouts=6,speeds=[.98,1.,1.02])
    (run/'s-check.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(summary)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('private',type=Path)
    collect(a.parse_args().private.resolve())
