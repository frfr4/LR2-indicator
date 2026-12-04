"""실제 7키 원본 7,188개에서 세 가지 재타 구절을 세 속도로 독립 재생한다."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'jackruns'))
# Import under a distinct name: this entry point shares its basename with the older extractor.
from importlib.util import module_from_spec, spec_from_file_location
spec=spec_from_file_location('known_jackruns',HERE.parent/'jackruns/extract.py')
known=module_from_spec(spec)
spec.loader.exec_module(known)
VIEWS=('features','speed98','speed102')
COSTS=('short_handoff','chord_core','long_anchor')
EVENTS=('short_events','chord_events','anchor_events')


def controls(exe,version):
    samples={
        '55_22_11':([16,16,2,2,1,1],(2,0,0)),
        'triples':([1]*3+[2]*3+[4]*3,(2,0,0)),
        'pairs_loop':([1,1,2,2]*4,(7,0,0)),
        'fixed_single':([1]*6,(0,0,3)),
        'one_simple_chord':([3],(0,0,0)),
        'fixed_chord':([3]*6,(0,5,6)),
        'core_with_decoration':([7,11,19,35,67],(0,4,4)),
        'pivot_overlap':([3,3,5,5],(1,2,1)),
        'simple_trill':([1,2]*7,(0,0,0)),
        'disjoint_chord_trill':([3,12]*6,(0,0,0)),
        'varying_accompaniment':([1,2,1,4,1,8,1],(0,0,1)),
        'constant_anchor_and_rotating_notes':([1|(1<<(1+i%6)) for i in range(120)],(0,0,219 if version=='v1' else 117)),
        'two_real_anchors_with_rotation':([3|(1<<(2+i%5)) for i in range(30)],(0,29,69 if version=='v1' else 54)),
        'varying_accompaniment_and_fixed_anchor':([3,5,3,9,3,17,3],(0,0,5)),
    }
    checks=0
    for name,(keys,expected) in samples.items():
        for spacing in (.045,.111,1.0):
            txt=''.join(f'{i*spacing:.17g} {i*.25:.17g} 0 {mask}\n' for i,mask in enumerate(keys))
            base=None
            for rate in (1.,.98,1.02):
                s=subprocess.check_output([*exe,'--rows',str(rate)],input=txt,text=True)
                row=next(csv.DictReader(io.StringIO(s),delimiter='\t'))
                assert tuple(int(row[k]) for k in EVENTS)==expected,(name,row,expected)
                raw=[float(row[c]) for c in COSTS]
                assert [x>0 for x in raw]==[x>0 for x in expected]
                if base is None:base=raw
                for x,y in zip(raw,base,strict=True):assert abs(x-y*rate)<1.e-8*max(1.,abs(x))
                checks+=1
    return checks


def run(private,source,exe,version):
    paths=known.input_paths(private)
    rows=sorted(paths)
    cmd=[exe]+(['--v1'] if version=='v1' else [])
    checks=controls(cmd,version)
    dest=private/'jackroles-20261204'/('v1-replay' if version=='v1' else 'v2')
    dest.mkdir(exist_ok=True,parents=True)
    dependencies=[HERE/'extract.cpp',HERE/'roles.hpp',HERE/'extract.py',HERE.parent/'jackruns/runs.hpp',
                  HERE.parent/'jackruns/read.hpp',HERE.parent/'jackruns/extract.py',
                  HERE.parents[2]/'identifiability/events/events.hpp',
                  source/'LR2/chart_radar/hands_s.hpp',exe]
    signatures={str(x.relative_to(HERE.parents[3])) if x.is_relative_to(HERE.parents[3]) else x.name:known.digest(x) for x in dependencies}
    key=hashlib.sha256(json.dumps(signatures,sort_keys=True).encode()).hexdigest()
    cache=dest/'checkpoints'/key;cache.mkdir(parents=True,exist_ok=True)
    changed=0;least=0.;error=0.
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        handles={v:(Path(tmp)/(v+'.tsv')).open('w') for v in VIEWS}
        try:
            for h in handles.values():h.write('\t'.join(('md5',*COSTS,*EVENTS))+'\n')
            for start in range(0,len(rows),64):
                ids=rows[start:start+64];path=cache/f'{start}.tsv'
                if not path.exists():
                    for md in ids:
                        if hashlib.md5(paths[md].read_bytes()).hexdigest()!=md:raise ValueError('MD5 불일치 '+md)
                    raw=subprocess.check_output([*cmd,'--batch'],input=''.join(str(paths[k])+'\n' for k in ids),text=True)
                    partial=path.with_suffix('.partial');partial.write_text(raw);partial.replace(path);changed+=1
                with path.open() as f:
                    chunk=list(csv.DictReader(f,delimiter='\t'))
                if [(x['md5'],x['view']) for x in chunk]!=[(k,v) for k in ids for v in VIEWS]:
                    raise ValueError('잘못된 체크포인트')
                for j in range(0,len(chunk),3):
                    base,slow,fast=chunk[j:j+3]
                    for k in EVENTS:assert base[k]==slow[k]==fast[k]
                    for k in COSTS:
                        a,b,c=map(float,(slow[k],base[k],fast[k]))
                        least=min(least,b-a,c-b)
                        error=max(error,abs(a-.98*b)/max(1.,b),abs(c-1.02*b)/max(1.,b))
                    for x in (base,slow,fast):
                        handles[x['view']].write('\t'.join(x[k] for k in ('md5',*COSTS,*EVENTS))+'\n')
        finally:
            for h in handles.values():h.close()
        if least<0 or error>1.e-8:raise ValueError(('가속성 위반',least,error))
        for v in VIEWS:(Path(tmp)/(v+'.tsv')).replace(dest/(v+'.tsv'))
    sha={v:known.digest(dest/(v+'.tsv')) for v in VIEWS}
    result=dict(revision=version,n=len(rows),source=signatures,sha256=sha,synthetic=checks,speed_min_gain=least,
                speed_max_relative_error=error,changed_chunks=changed,layout_order='1234567 7654321 1357246 6427531 1324657 7564231')
    (dest/'features.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('source',type=Path);p.add_argument('exe',type=Path)
    p.add_argument('--version',choices=('v1','v2'),default='v2')
    a=p.parse_args();run(a.private.resolve(),a.source.resolve(),a.exe.resolve(),a.version)
