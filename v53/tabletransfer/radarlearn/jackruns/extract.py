"""동결한 7,188개 MD5에서 2·3·4·5+타 운동량을 체크포인트로 재생한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile

HERE=Path(__file__).resolve().parent
VIEWS=('features','speed98','speed102','shuffle')


def digest(path):
    with path.open('rb') as src:return hashlib.file_digest(src,'sha256').hexdigest()


def input_paths(private):
    data=private/'radarlearn-20261204/data'
    with (data/'charts.tsv').open() as src:
        ids=[r['md5'] for r in csv.DictReader(src,delimiter='\t')]
    roots=[private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external']
    paths={}
    for k in ids:paths[k]=next(p for root in roots if (p:=root/(k+'.bms')).is_file())
    external=data/'external'
    with (external/'physical-relative.tsv').open() as src:
        more={r['md5']:external/r['bms'] for r in csv.DictReader(src,delimiter='\t')}
    if set(paths)&set(more) or (len(paths),len(more))!=(6420,768):raise ValueError('원본 범위 변경')
    return paths|more


def controls(exe):
    cases={}
    checks=0
    def play(masks,beats,seconds,stops=None,speed=1.):
        pause=[0.]*len(masks) if stops is None else stops
        src=''.join(f'{t:.17g} {b:.17g} {s:.17g} {k}\n' for t,b,s,k in zip(seconds,beats,pause,masks,strict=True))
        txt=subprocess.check_output([exe,'--rows',str(speed)],input=src,text=True)
        return {k:float(v) for k,v in next(csv.DictReader(io.StringIO(txt),delimiter='\t')).items() if k!='md5'}
    def run(masks,beat_step,seconds,**kw):
        return play(masks,[i*beat_step for i in range(len(masks))],[seconds*i for i in range(len(masks))],**kw)
    for div in (3,4,6,8):
        for dt in (.045,.1,.4,1.3):
            for size in (2,3,4,5):
                keys=([1]*size+[2]*size)*4
                r=run(keys,1/div,dt)
                p='run'+(str(size) if size<5 else '5p')
                assert r[p+'_count']==8 and r[p+'_hits']==8*size and r[p+'_intervals']==8*(size-1)
                assert sum(r[k+'_count'] for k in ('run2','run3','run4','run5p') if k!=p)==0
                checks+=1
            anchor=[1,2,1,4,1,8,1,16,1]
            r=run(anchor,1/div,dt)
            assert r['run5p_count']==1 and r['run5p_noncyclic_rate']>0
            trill=run([1,2]*6,1/div,dt)
            assert trill['run5p_count']==2 and trill['run5p_cyclic_rate']>0 and trill['run5p_noncyclic_rate']==0
            slow=run([1]*4,1.,dt)
            assert slow['run4_count']==1 and slow['run4_direct_rate']>0
            assert run(anchor,2/div,dt)==r
            for speed in (.98,1.02):
                shifted=run(anchor,1/div,dt,speed=speed)
                for k,v in shifted.items():
                    ratio=speed if k.endswith(('_rate','_hz')) else 1/speed if k.endswith('_ms') else 1.
                    assert abs(v-r[k]*ratio)<=1.e-10*max(1.,abs(v)),(k,v,r[k])
            checks+=6
    for keys,expected in [([1]*5,'constant_5'),([1,2]*6,'symmetric_trill'),([1,2,1,4,1,8,1,16,1],'variable_accompaniment')]:
        r=run(keys,.25,.1)
        cases[expected]={k:r['run5p_'+k] for k in ('count','hits','intervals','cyclic_rate','noncyclic_rate')}
    # Same physical and scored delay from an explicit STOP is a hiatus.
    stopped=play([1]*6,[0,.25,.5,.75,1.,1.25],[0,.1,.2,1.3,1.4,1.5],[0,0,0,2.5,2.5,2.5])
    assert stopped['run3_count']==2 and stopped['hiatus_intervals']==1
    return dict(synthetic_conditions=checks+1,cases=cases,stop_split=True)


def extract(private,exe,own=None):
    own=own or (private/'jackruns-20261204')
    own.mkdir(parents=True,exist_ok=True)
    paths=input_paths(private);ids=sorted(paths)
    check=controls(exe)
    file_sha={p.name:digest(p) for p in [HERE/'runs.hpp',HERE/'read.hpp',HERE/'extract.cpp',HERE/'extract.py',exe]}
    stamp=hashlib.sha256(json.dumps(file_sha,sort_keys=True).encode()).hexdigest()
    cache=own/'feature-cache'/stamp;cache.mkdir(parents=True,exist_ok=True)
    chunks=[];computed=0
    for start in range(0,len(ids),64):
        keys=ids[start:start+64]
        path=cache/(str(start)+'.tsv')
        if not path.exists():
            for k in keys:
                if hashlib.md5(paths[k].read_bytes()).hexdigest()!=k:raise ValueError('원본 MD5 불일치 '+k)
            data=subprocess.check_output([exe,'--batch'],input=''.join(str(paths[k])+'\n' for k in keys),text=True)
            rr=list(csv.DictReader(io.StringIO(data),delimiter='\t'))
            if [(r['md5'],r['view']) for r in rr]!=[(k,v) for k in keys for v in VIEWS]:raise ValueError('불완전한 청크')
            tmp=path.with_suffix('.partial');tmp.write_text(data);tmp.replace(path);computed+=1
        chunks.append(path)
    with tempfile.TemporaryDirectory(dir=own) as tmp:
        output={v:(Path(tmp)/(v+'.tsv')).open('w') for v in VIEWS}
        try:
            header=None
            for p in chunks:
                with p.open() as f:
                    cols=f.readline().rstrip('\n').split('\t')
                    if header is None:
                        header=cols
                        for out in output.values():out.write('\t'.join([cols[0],*cols[2:]])+'\n')
                    if cols!=header:raise ValueError('특징 헤더 변경')
                    for line in f:
                        k,view,values=line.split('\t',2)
                        output[view].write(k+'\t'+values)
        finally:
            for out in output.values():out.close()
        for v in VIEWS:(Path(tmp)/(v+'.tsv')).replace(own/(v+'.tsv'))
    sha={v:digest(own/(v+'.tsv')) for v in VIEWS}
    summary=dict(rows=len(ids),numeric_columns=len(header)-2,sha256=sha,source_sha256=file_sha,checks=check)
    (own/'feature-manifest.json').write_text(json.dumps(summary,indent=2)+'\n')
    print('전체',len(ids),'이번 계산 청크',computed,sha,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('exe',type=Path)
    p.add_argument('--output',type=Path,help='독립 검산용 비공개 출력 폴더')
    a=p.parse_args();extract(a.private.resolve(),a.exe.resolve(),a.output)
