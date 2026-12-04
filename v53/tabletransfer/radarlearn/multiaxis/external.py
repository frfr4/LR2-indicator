"""추가 원본 BMS에서 학습을 거치지 않고 동결 모델 C++의 8축을 저장한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import tempfile

from audit import cpp
from data import AXES,sha


def score(private,charts,dest):
    own=private/'radarlearn-20261204/multiaxis'
    frozen=json.loads((own/'frozen.json').read_bytes())
    key=sha(own/'frozen.json')+'-'+sha(own/'priced')[:16]
    cache=own/'external-cache'/key
    cache.mkdir(parents=True,exist_ok=True)
    if charts.is_file():
        with charts.open() as f:
            files=list(csv.DictReader(f,delimiter='\t'))
        paths=[Path(r['bms']) for r in files]
        if [p.stem for p in paths]!=sorted(set(r['md5'] for r in files)):
            raise ValueError('원본 명세 정렬·중복 불일치')
        if any(r['md5']!=p.stem for r,p in zip(files,paths)):
            raise ValueError('원본 경로 MD5 불일치')
    else:
        paths=sorted(charts.glob('*.bms'))
    if not paths:raise ValueError('입력 원본이 비어 있음')
    for chunk in range(0,len(paths),12):
        to_score={}
        for p in paths[chunk:chunk+12]:
            raw=p.read_bytes()
            if hashlib.md5(raw).hexdigest()!=p.stem:raise ValueError('원본 MD5 불일치 '+str(p))
            if not (cache/(p.stem+'.json')).exists():to_score[p.stem]=p
        if not to_score:continue
        result=cpp(own,frozen['model'],'bms',list(map(str,to_score.values())))
        if set(to_score)!=set(result):raise ValueError('불완전한 결과')
        for md,v in result.items():
            target=cache/(md+'.json')
            part=target.with_suffix('.partial')
            part.write_text(json.dumps(dict(source_sha256=sha(to_score[md]),scores=v[:8].tolist()),allow_nan=False)+'\n')
            part.replace(target)
    with tempfile.NamedTemporaryFile(dir=dest.parent,mode='w',delete=False) as output:
        w=csv.writer(output,delimiter='\t',lineterminator='\n')
        w.writerow(('md5',*AXES))
        for p in paths:
            row=json.loads((cache/(p.stem+'.json')).read_bytes())
            if row['source_sha256']!=sha(p):raise ValueError('재개 원본의 SHA가 달라짐')
            w.writerow([p.stem,*[format(v,'.17g') for v in row['scores']]])
        tmp=Path(output.name)
    tmp.replace(dest)
    print('추가 원본 수',len(paths),sha(dest),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('charts',type=Path)
    p.add_argument('destination',type=Path)
    a=p.parse_args()
    score(a.private.resolve(),a.charts.resolve(),a.destination.resolve())
