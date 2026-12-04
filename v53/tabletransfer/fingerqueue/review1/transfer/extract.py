"""중첩 개발 원곡에만 실제 S 타건·스크롤 시계를 복원한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import numpy as np

HERE=Path(__file__).resolve().parent
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(private,source):
    base=private/'review1-transfer-20261204'
    keys=list(np.load(base/'nested-s/final.npz',allow_pickle=False)['md5'])
    folders=[private/s for s in ('tabletransfer/charts','identifiability-sources/charts','identifiability-sources/external')]
    files=[];digests=[]
    for k in keys:
        f=next(q for d in folders if (q:= d/(k+'.bms')).is_file())
        raw=f.read_bytes()
        if hashlib.md5(raw).hexdigest()!=k:raise ValueError('BMS MD5 오류')
        digests.append(hashlib.sha256(raw).hexdigest())
        files.append(f)
    exe=base/'measure'
    headers=source/'LR2/chart_radar'
    subprocess.run(['c++','-O2','-std=c++17','-I'+str(headers),str(HERE/'measure.cpp'),'-o',str(exe)],check=True)
    identity=dict(catalog=hashlib.sha256(''.join(digests).encode()).hexdigest(),binary=sha(exe),
                  measure=sha(HERE/'measure.cpp'),rows=len(keys))
    dst=base/'features.tsv'
    tmp=base/'features.tsv.partial'
    with tmp.open('w') as out:
        subprocess.run([exe],input=''.join(str(f)+'\n' for f in files),text=True,stdout=out,check=True)
    with tmp.open() as f:rows=list(csv.DictReader(f,delimiter='\t'))
    if [r['md5'] for r in rows]!=keys:raise ValueError("원본 행 불일치")
    tmp.replace(dst)
    identity['features_sha256']=sha(dst)
    (base/'features.json').write_text(json.dumps(identity,indent=2)+'\n')
    print(json.dumps(identity))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path);ap.add_argument('source',type=Path)
    a=ap.parse_args()
    os.umask(0o077)
    run(a.private.resolve(),a.source.resolve())
