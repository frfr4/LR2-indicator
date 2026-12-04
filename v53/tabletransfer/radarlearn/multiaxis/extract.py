"""원본 MD5를 검증하고 15개 운동 비용, 대조 운동 및 원속 전후 JACK 비용을 체크포인트화한다."""
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def collect(private,mode):
    own=private/'radarlearn-20261204/multiaxis'
    data=private/'radarlearn-20261204/data'
    with (data/'charts.tsv').open() as f:
        charts=list(csv.DictReader(f,delimiter='\t'))
    md=sorted(r['md5'] for r in charts)
    source={}
    for directory in (private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external'):
        for path in directory.glob('*.bms'): source.setdefault(path.stem,path)
    h=hashlib.sha256()
    for p in (own/'probe',HERE/'extract.py',data/'charts.tsv'): h.update(p.read_bytes())
    chunks=own/'cache'/h.hexdigest()/mode
    chunks.mkdir(parents=True,exist_ok=True)
    output=[]
    for start in range(0,len(md),64):
        ids=md[start:start+64]
        dst=chunks/(str(start)+'.tsv')
        if not dst.exists():
            for k in ids:
                path=source[k]
                if hashlib.md5(path.read_bytes()).hexdigest()!=k:raise ValueError(k)
            result=subprocess.check_output([own/'probe',mode],input=''.join(str(source[k])+'\n' for k in ids),text=True)
            got=[r.split('\t',1)[0] for r in result.splitlines()]
            if mode!='pairs' and got!=ids:raise ValueError('missing features')
            if mode=='pairs' and got!=[k for k in ids if k in set(got)]:raise ValueError('bad pairs')
            tmp=dst.with_suffix('.partial')
            tmp.write_text(result)
            tmp.replace(dst)
        output.append(dst)
    final=own/(mode+'.tsv')
    tmp=final.with_suffix('.partial')
    with tmp.open('wb') as f:
        for p in output: f.write(p.read_bytes())
    tmp.replace(final)
    print(mode,len(md),hashlib.sha256(final.read_bytes()).hexdigest(),flush=True)


if __name__=='__main__':
    private=Path(sys.argv[1]).resolve()
    for mode in sys.argv[2:]: collect(private,mode)
