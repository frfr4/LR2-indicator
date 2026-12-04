"""원본 BMS를 최대 두 프로세스로 세 속도에서 읽고 MD5 단위 청크를 안전하게 보존한다."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
mod=importlib.util.spec_from_file_location('known_paths',HERE.parents[1]/'jackruns/extract.py')
known=importlib.util.module_from_spec(mod)
mod.loader.exec_module(known)


def synthetic(exe):
    count=0
    for masks,expect in [([1]*9,(False,False,True)),([3]*9,(False,True,True)),
                         ([1,1,2,2,4,4]*3,(True,False,False)),([1,2]*10,(False,False,False)),
                         ([3,3,5,5]*3,(True,True,True))]:
        for dt in (.055,.14,.51):
            data=''.join(f'{i*dt:.17g} {i*.25} 0 {k}\n' for i,k in enumerate(masks))
            a=list(csv.DictReader(io.StringIO(subprocess.check_output([exe,'--rows'],text=True,input=data)),delimiter='\t'))
            for j,k in enumerate(('short','chord','anchor')):
                for tau in (75,180,450):
                    mem=[float(r[f'memory_{k}_{tau}']) for r in a]
                    one=[float(r[f'recent_{k}_{tau}']) for r in a]
                    assert (mem[1]>0)==expect[j] and mem==sorted(mem) and one==sorted(one)
                    assert all(x>=y for x,y in zip(mem,one))
                    if k=='anchor' and expect[j]:assert mem[1]>one[1]
                    count+=1
    return count


def extract(private,exe):
    dest=private/'jackroles-recovery-20261204'
    paths=known.input_paths(private);ids=sorted(paths)
    assert len(ids)==7188
    stamp={str(q.name):known.digest(q) for q in (exe,HERE/'measure.cpp',HERE/'extract.py',HERE.parent/'roles.hpp',
           HERE.parents[1]/'jackruns/read.hpp',HERE.parents[1]/'jackruns/runs.hpp',HERE/'protocol.md')}
    run=hashlib.sha256(json.dumps(stamp,sort_keys=True).encode()).hexdigest()
    cache=dest/'chunks'/run;cache.mkdir(parents=True,exist_ok=True)
    conditions=synthetic(exe)
    def chunk(start):
        keys=ids[start:start+64];p=cache/f'{start:05d}.tsv'
        if not p.exists():
            for md in keys:
                if hashlib.md5(paths[md].read_bytes()).hexdigest()!=md:raise ValueError('원본 MD5 불일치')
            data=subprocess.check_output([exe],text=True,input=''.join(str(paths[k])+'\n' for k in keys))
            table=list(csv.DictReader(io.StringIO(data),delimiter='\t'))
            if [(r['md5'],float(r['rate'])) for r in table]!=[(k,v) for k in keys for v in (.98,1.,1.02)]:raise ValueError('잘린 청크')
            tmp=p.with_suffix('.partial');tmp.write_text(data);tmp.replace(p)
        return p
    with ThreadPoolExecutor(2) as pool:files=list(pool.map(chunk,range(0,len(ids),64)))
    output=dest/'features.tsv';tmp=output.with_suffix('.partial')
    low=0.;cells=0
    with tmp.open('w') as stream:
        for i,p in enumerate(files):
            with p.open() as f:
                hdr=f.readline()
                if not i:stream.write(hdr);header=hdr
                if hdr!=header:raise ValueError('헤더 변경')
                for line in f:stream.write(line)
    with tmp.open() as f:
        rows=csv.DictReader(f,delimiter='\t');ks=rows.fieldnames[2:]
        for md in ids:
            gr=[next(rows) for _ in range(3)]
            if any(r['md5']!=md for r in gr):raise ValueError('원본 순서 불일치')
            for k in ks:
                a,b,c=(float(r[k]) for r in gr)
                if not 0<=a<=b<=c<float('inf'):raise ValueError(('비유한값 또는 가속 하락',md,k,a,b,c))
                low=min(low,b-a,c-b);cells+=2
        if next(rows,None) is not None:raise ValueError('추가 행')
    tmp.replace(output)
    result=dict(charts=len(ids),fields=18,actual_speeds=[.98,1.,1.02],source=stamp,sha256=known.digest(output),
                synthetic_comparisons=conditions,speed_comparisons=cells,min_gain=low)
    (dest/'features.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('exe',type=Path)
    a=p.parse_args();extract(a.private.resolve(),a.exe.resolve())
