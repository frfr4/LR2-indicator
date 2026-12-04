"""Shared private input readers and deterministic public summaries for v53T."""
from pathlib import Path
import sys,os,hashlib,json,csv,gzip,io
HERE=Path(__file__).resolve().parent
S=HERE.parent/'fingering'
OUT=HERE/'results'
sys.path.insert(0,str(S))
from training import load,metric,METRICS,np,read_table
def atomic(path,data):
    path=Path(path)
    tmp=path.with_suffix(path.suffix+'.part')
    tmp.write_bytes(data)
    tmp.replace(path)
def save(name,head,rows):
    fp=io.StringIO()
    csv.writer(fp,delimiter='\t',lineterminator='\n').writerows([head,*rows])
    data=fp.getvalue().encode()
    atomic(OUT/name,gzip.compress(data,mtime=0) if name.endswith('.gz') else data)
def dump(path,value):
    atomic(path,(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n').encode())
def folds(d,repeat):
    if not repeat:return d['fold']
    return np.array([int(hashlib.sha256(f'T{repeat}/{k}'.encode()).hexdigest()[:8],16)%5 for k in d['family']])
def auxpath(repeat,f):
    return Path(f't_aux_{repeat}_{f}.npz' if repeat else f's_aux_{f}.npz')
def data_hash(files):
    h=hashlib.sha256()
    for p in files:
        p=Path(p);h.update(p.name.encode());h.update(p.read_bytes())
    return h.hexdigest()
