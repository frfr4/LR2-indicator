"""이전 S C++ 재생값 대조와 실제 decoder의 게이지·동작 분리 대조."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile

AXES=('notes','tech','delay','jack','chord','stamina','scratch','soflan')


def quantile(values, fraction):
    x=sorted(values)
    pos=(len(x)-1)*fraction
    a=int(pos); b=min(a+1,len(x)-1)
    return x[a]+(x[b]-x[a])*(pos-a)


def reading(path):
    with path.open() as source:
        yield from csv.DictReader(source,delimiter='\t')


def parity(native, earlier, require_all):
    old={}
    for line in earlier.read_text().splitlines():
        md,e,h,_,_,*more=line.split()
        if md in old or len(more)!=14: raise ValueError('invalid original C++ replay table')
        old[md]=[float(x) for x in (e,h,*more[:8])]
    if len(old)!=2835: raise ValueError('expected original 2,835 charts')
    fields=['s_easy','s_hard',*('axis_'+v for v in AXES)]
    delta={k:[] for k in fields}
    cents=[0]*10
    availability=0
    seen=set()
    rows=new=0
    for row in reading(native):
        rows+=1
        md=row['md5']
        if md in seen: raise ValueError('duplicate probe MD5')
        seen.add(md)
        if md not in old:
            new+=1
            continue
        baseline=old[md]
        availability+=((baseline[0]!=-1.)!=(row['gauge_easy_available']=='1'))
        for j,k in enumerate(fields):
            value=float(row[k])
            delta[k].append(abs(value-baseline[j]))
            def display(v):
                return math.copysign(math.floor(abs(v*100.)+.5),v)
            cents[j]+=display(value)!=display(baseline[j])
    n=len(delta[fields[0]])
    if not n or require_all and n!=2835: raise ValueError(f'incomplete historical coverage: {n}')
    return dict(old=n,new=new,rows=rows,easy_availability_mismatches=availability,
                absolute_differences={k:dict(max=max(v),mean=statistics.fmean(v),p99=quantile(v,.99),
                                            displayed_hundredths_differ=cents[j]) for j,(k,v) in enumerate(delta.items())})


def controls(exe):
    def bms(total,pattern,tail):
        return (f'#PLAYER 1\n#BPM 137\n#TOTAL {total}\n#RANK 2\n'+
                ''.join(f'#{m:03d}11:{pattern}\n#{m:03d}13:0001000100010001\n#{m:03d}16:01000000\n'
                        for m in range(1,10))+f'#01052:01{tail}\n#01011:00010001\n').encode()
    with tempfile.TemporaryDirectory() as temp:
        def probe(samples):
            paths=[]
            for data in samples:
                p=Path(temp)/(hashlib.md5(data).hexdigest()+'.bms');p.write_bytes(data);paths.append(p)
            proc=subprocess.run([exe.resolve()],input=''.join(str(p)+'\n' for p in paths),text=True,
                                capture_output=True,check=True)
            if proc.stderr: raise ValueError(proc.stderr)
            out=list(csv.DictReader(proc.stdout.splitlines(),delimiter='\t'))
            if len(out)!=len(samples): raise ValueError('missing control row')
            return out
        samples=[bms(t,'0100010001000100','000100') for t in (65,95,160,200,300,400,600)]
        rows=probe(samples)
        motion=[k for k in rows[0] if k.startswith('motion_')]
        if not all(all(r[k]==rows[0][k] for k in motion) for r in rows):
            raise ValueError('TOTAL leaked into motor features')
        groups={}
        for r in rows: groups.setdefault(r['gauge_poor'],[]).append(r)
        same_cost=0
        for group in groups.values():
            for i,a in enumerate(group):
                for b in group[:i]:
                    if a['s_hard']!=b['s_hard']:
                        raise ValueError('TOTAL changed S HARD at equal actual POOR')
                    same_cost+=1
        if not same_cost: raise ValueError('test never paired equal HARD cost')
        if len({r['gauge_gain'] for r in rows})!=len(rows): raise ValueError('unexpected gain')
        short,long=probe([bms(300,'0100010001000100',s) for s in ('010000','000001')])
        if (float(short['motion_key_hold_seconds'])>=float(long['motion_key_hold_seconds'])
            or short['motion_heads']!=long['motion_heads']): raise ValueError('tail fidelity')
        return dict(total_levels=len(rows),total_invariant_motion_features=len(motion),
                    equal_poor_hard_pairs=same_cost,ln_duration_control=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('probe',type=Path)
    p.add_argument('native',type=Path)
    p.add_argument('earlier',type=Path)
    p.add_argument('--require-all',action='store_true')
    args=p.parse_args()
    print(json.dumps(dict(controls=controls(args.probe),parity=parity(args.native,args.earlier,args.require_all)),
                     sort_keys=True,indent=2))
