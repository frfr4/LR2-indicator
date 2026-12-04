"""동결 네 표의 S 원시속도 캐시를 재사용하고 새 손동작은 원본마다 체크포인트한다."""
import argparse
import csv
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
ORDERS=('1234567','7654321','1357246','6427531','1324657','7564231')
AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open() as f:
        return list(csv.DictReader(f,delimiter='\t'))
def write(p,data):
    q=p.with_suffix(p.suffix+'.partial')
    q.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    q.replace(p)
def save(p,**data):
    q=p.with_suffix('.tmp.npz')
    np.savez_compressed(q,**data)
    q.replace(p)
def extract(root):
    table=root/'tabletransfer'
    out=root/'radarlearn-20261204/returns'
    axes=rows(table/'native.tsv')
    keys=[r['md5'] for r in axes]
    sqlite,=list((table/'speed').glob('*.sqlite'))
    if sha(sqlite)!='d91f3309cd87ed8b577605048675ecdccdcadba8fdc7bed71e2a981560963f25':raise ValueError('기존 속도 체크포인트 불일치')
    old=sqlite3.connect(f'file:{sqlite}?mode=ro',uri=True)
    exact={k:np.array(s.split('\t')[3:39],float).reshape(6,3,2) for k,s in old.execute('select md,line from done')}
    ver=hashlib.sha256((sha(out/'probe')+sha(table/'native.tsv')+sha(Path(__file__))).encode()).hexdigest()
    db=sqlite3.connect(out/(ver+'.sqlite'))
    db.execute('create table if not exists features(md text primary key,sha text, line text)')
    cached={r[0] for r in db.execute('select md from features')}
    roots=[table/'charts',root/'identifiability-sources/charts',root/'identifiability-sources/external']
    waiting=[k for k in keys if k not in cached]
    for start in range(0,len(waiting),32):
        chunk=waiting[start:start+32]
        paths=[next(d/(k+'.bms') for d in roots if (d/(k+'.bms')).exists()) for k in chunk]
        versions=[]
        for k,p in zip(chunk,paths):
            data=p.read_bytes()
            if hashlib.md5(data).hexdigest()!=k:raise ValueError('원본 변경')
            versions.append(hashlib.sha256(data).hexdigest())
        commands=''.join(f'file {p} {int(k not in exact)}\n' for p,k in zip(paths,chunk))
        lines=subprocess.check_output([out/'probe'],input=commands,text=True).splitlines()
        if len(lines)!=len(paths)*6:raise RuntimeError('원본 행 누락')
        for i,(k,h) in enumerate(zip(chunk,versions)):
            select=lines[6*i:6*i+6]
            if any(r.split('\t')[:2]!=[k,o] for r,o in zip(select,ORDERS)):raise RuntimeError('배치 순서 오류')
            db.execute('insert into features values(?,?,?)',(k,h,'\n'.join(select)))
        db.commit()
        if start%320==0:print('추출',start+len(chunk),'/',len(waiting),flush=True)
    xx=[]; base=[]; speed=[]
    for k in keys:
        lines=db.execute('select line from features where md=?',(k,)).fetchone()[0].splitlines()
        val=np.array([l.split('\t')[2:] for l in lines],float)
        xx.append(val[:,1:])
        base.append(exact[k][0,1,0] if k in exact else val[0,0])
        speed.append(exact.get(k,np.full((6,3,2),np.nan)))
    axis=np.array([[float(r['axis_'+c.lower().replace('-','')]) for c in AXES] for r in axes])
    if not np.array_equal(np.floor(100*np.array(base)+.5)/100,axis[:,3]):raise ValueError('전곡 S 원속 불일치')
    save(out/'real.npz',md5=keys,x=xx,base=base,axis=axis,speed=speed)
    write(out/'extraction.json',dict(charts=len(keys),version=ver,source_manifest_sha=sha(table/'chart-SHA256SUMS'),real_sha=sha(out/'real.npz'),existing_speed=len(exact),new_raw_origin=len(keys)-len(exact),probe_sha=sha(out/'probe')))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    extract(p.parse_args().private)
