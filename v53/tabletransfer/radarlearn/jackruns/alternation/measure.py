"""두 레인의 짤연타 교대를 실제 발음에서 검산하고 차분별 비공개 특징을 저장한다."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import sqlite3
import subprocess

HERE=Path(__file__).resolve().parent
FIELDS=['rows','switches','full_grip','multiple_projections','continued','parallel_anchor','peak_hz','l4_hz','full_l4','projected_only_l4','continued_l4','parallel_l4']


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def table(path):
    with path.open() as f:
        return list(csv.DictReader(f,delimiter='\t'))


def controls(exe):
    examples=[]
    def add(name,masks,n,full,recurring,anchor,scale,spaced=False):
        moments=[(i if not spaced or i<2 else i+8)/scale for i in range(len(masks))]
        examples.append((name,moments,masks,(n,full,recurring,anchor)))
    for first in range(7):
        for second in range(first+1,7):
            a,b=1<<first,1<<second
            extra=next(1<<i for i in range(7) if (1<<i)&(a|b)==0)
            for hz in (2.,4.,8.,10.4,16.):
                for size1 in (1,2,3,4,5):
                    for size2 in (1,2,3,4,5):
                        masks=([a]*size1+[b]*size2)*3
                        ok=size1 in (2,3) and size2 in (2,3)
                        add(f'{len(examples)}',masks,5*ok,5*ok,4*ok,0,hz)
                # 매 행에 다른 레인의 긴 축을 추가해도 A/B의 묶음은 남는다.
                masks=[a|extra,a|extra,b|extra,b|extra]*3
                add(f'{len(examples)}',masks,5,0,4,5,hz)
                add(f'{len(examples)}',[a,a,b,b],0,0,0,0,hz,spaced=True)
    text=''.join(' '.join([name,*[f'{t:.17g} {m}' for t,m in zip(times,ms)]])+'\n'
                 for name,times,ms,want in examples)
    result=subprocess.run([exe,'--rows'],input=text,text=True,capture_output=True,check=True)
    lines=result.stdout.splitlines()
    if len(lines)!=len(examples):raise ValueError('합성 조건 출력 누락')
    for (name,times,ms,want),line in zip(examples,lines):
        key,*cols=line.split('\t')
        values=dict(zip(FIELDS,map(float,cols),strict=True))
        got=tuple(values[k] for k in ('switches','full_grip','continued','parallel_anchor'))
        if key!=name or got!=want:raise ValueError((key,want,got,ms))
        if want[0] and not math.isclose(values['peak_hz'],1./(times[1]-times[0]),rel_tol=1e-10):
            raise ValueError('재타 속도 재현 불일치')
    return len(examples)


def collect(private,exe):
    data=private/'radarlearn-20261204/data'
    out=private/'jackruns-20261204/alternation'
    out.mkdir(parents=True,exist_ok=True)
    chosen={r['md5'] for r in table(data/'charts.tsv')}
    external=table(data/'external/physical-relative.tsv')
    paths={r['md5']:data/'external'/r['bms'] for r in external}
    for folder in ('tabletransfer/charts','identifiability-sources/charts','identifiability-sources/external'):
        for path in (private/folder).glob('*.bms'):
            if path.stem in chosen:paths.setdefault(path.stem,path)
    if len(chosen)!=6420 or len(external)!=768 or len(paths)!=7188:raise ValueError('원본 집합 불일치')
    sources=hashlib.sha256()
    for md,p in sorted(paths.items()):
        raw=p.read_bytes()
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError('원본 MD5 불일치')
        sources.update(md.encode()+hashlib.sha256(raw).digest())
    sig=hashlib.sha256((sha(exe)+sources.hexdigest()+sha(Path(__file__))).encode()).hexdigest()
    cases=controls(exe)
    with sqlite3.connect(out/(sig+'.sqlite')) as db:
        db.execute('create table if not exists done (md text primary key, row text not null)')
        saved={md for md, in db.execute('select md from done')}
        todo=sorted(set(paths)-saved)
        for start in range(0,len(todo),128):
            block=todo[start:start+128]
            lines=subprocess.check_output([exe],input=''.join(str(paths[k])+'\n' for k in block),text=True).splitlines()
            if [v.split('\t')[0] for v in lines]!=block:raise ValueError('원본 식별 불일치')
            with db:db.executemany('insert into done values(?,?)',zip(block,lines))
        rows=[v for (v,) in db.execute('select row from done order by md')]
    dst=out/'features.tsv'
    temp=dst.with_suffix('.partial')
    temp.write_text('md5\t'+'\t'.join(FIELDS)+'\n'+'\n'.join(rows)+'\n')
    temp.replace(dst)
    stats=dict(source_sha256=sources.hexdigest(),probe_sha256=sha(exe),rows=len(rows),controls=cases,
               fields=FIELDS,features_sha256=sha(dst),this_run_recomputed=len(todo))
    print(json.dumps(stats,ensure_ascii=False),flush=True)
    (out/'measured.json').write_text(json.dumps({k:v for k,v in stats.items() if k!='this_run_recomputed'},indent=2)+'\n')


if __name__=='__main__':
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('exe',type=Path)
    a=p.parse_args()
    collect(a.private,a.exe.resolve())
