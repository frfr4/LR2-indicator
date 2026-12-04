"""동결 후 정답 없이 실제 C++ 점수, 배속 단조 및 기존 합성 회귀를 검산한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

import numpy as np

from data import AXES,HERE,load,motions,sha,write
from model import predict

EXTRA=['6542371','4175263','3215647','5173642']


def cpp(own,model,mode,lines):
    params=[model['power'],*np.ravel(model['coef'])]
    text=' '.join(format(v,'.17g') for v in params)+'\n'+'\n'.join(lines)+'\n'
    result=subprocess.check_output([own/'priced',mode],input=text,text=True)
    return {r[0]:np.array(r[1:],float) for r in (line.split() for line in result.splitlines())}


def synthetic(private,own,model):
    with tempfile.TemporaryDirectory(dir=own) as tmp:
        # The historical fixture builder imports its own module named data.
        # A separate interpreter preserves both modules' normal imports.
        generator="""from pathlib import Path
import sys,json
sys.path.insert(0,sys.argv[1])
from layout_controls import synthetic_charts,speeds,orders,patterns
list(synthetic_charts(Path.cwd(),speeds))
print(json.dumps([list(patterns),orders,speeds]))
"""
        generated=subprocess.check_output([sys.executable,'-B','-c',generator,str(HERE.parents[2]/'fingering')],cwd=tmp,text=True)
        patterns,orders,speeds=json.loads(generated)
        raw=sorted(Path(tmp).glob('*.bms'))
        paths={}
        for p in raw:
            payload=p.read_bytes()
            md=hashlib.md5(payload).hexdigest()
            dst=Path(tmp)/(md+'.bms')
            dst.write_bytes(payload)
            paths[p.stem]=dst
        full=cpp(own,model,'bms',list(map(str,set(paths.values()))))
        cmd=[private/'axisroles/probe','bms',' '.join(orders+EXTRA),*raw]
        scaled={}
        for line in subprocess.check_output(cmd,text=True).splitlines():
            case,order,old_jack,*_=line.split()
            scaled[case,order]=float(old_jack)
        worst=0.;checked=0;clean=0;extra=0
        c=np.array(model['coef'])[3]
        case150={}
        for name in patterns:
            tag=name+'_150'
            case150[name]=full[paths[tag].stem][:5].tolist()
            for order in orders+EXTRA:
                seq=[]
                for bpm in speeds:
                    tag=f'{name}_{bpm}'
                    work=full[paths[tag].stem][8+9:8+12]
                    seq.append(c[0]*scaled[tag,order]+(work**model['power'])@c[1:])
                delta=np.diff(seq)
                worst=min(worst,float(delta.min()))
                checked+=len(delta);bad=int(sum(delta < -1e-10))
                if order in orders:clean+=bad
                else:extra+=bad
        assert checked==780 and clean==extra==0
        return dict(original_pairs=468,extra_random_pairs=312,declines=clean+extra,minimum_including_zero=worst,
                    at_150_original_layout=case150,
                    work_aggregation='12조건 평균. 추가 JACK 비용은 레인 전체 재명명·장비에 불변')


def direct(own,private,model,d,z):
    # The fixed public chart list supplies only MD5; no chart labels or survey responses.
    with (HERE.parents[1]/'blind30/v53s.csv').open(encoding='utf-8-sig') as f:
        fixed=[r['MD5'] for r in csv.DictReader(f)]
    roots=[private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external']
    maps={k:next(p for root in roots if (p:=root/(k+'.bms')).is_file()) for k in fixed}
    for k,p in maps.items(): assert hashlib.md5(p.read_bytes()).hexdigest()==k
    from_bms=cpp(own,model,'bms',list(map(str,maps.values())))
    ix={k:i for i,k in enumerate(d['md'])}
    maximum=max(float(abs(v[:8]-z[ix[k]]).max()) for k,v in from_bms.items())
    assert len(from_bms)==30 and maximum < 1e-8
    return dict(n=30,raw_cells=240,max_difference=maximum)


def run(private):
    own=private/'radarlearn-20261204/multiaxis'
    frozen=json.loads((own/'frozen.json').read_bytes())
    model=frozen['model']
    d=load(private,[])
    z=predict(d,model)
    lines=[' '.join([k,*[format(v,'.17g') for v in np.r_[s,w.ravel()]]]) for k,s,w in zip(d['md'],d['base'],d['work'])]
    priced=cpp(own,model,'matrix',lines)
    native=np.array([priced[k] for k in d['md']])
    c=np.array(model['coef'])[3]
    speed=motions(own/'speeds.tsv',d['md'],9).reshape(-1,3,3)
    same=np.abs(speed[:,1]-d['work'][:,3]).max()
    assert same<1e-10
    delta=np.diff(d['speeds'][:,:,0]*c[0]+(speed**model['power'])@c[1:],axis=1)
    assert (delta>=-1e-10).all()
    # The three JACK components depend on equality/reuse of original lanes only.
    # This invariance allows the already verified six-layout S raw rates to be reused.
    archive=private/'tabletransfer/speed'
    version=json.loads((archive/'result.json').read_bytes())['checkpoint']
    ix={k:i for i,k in enumerate(d['md'])}
    decl=0; worst=0.; n=0
    with sqlite3.connect((archive/(version+'.sqlite')).as_uri()+'?mode=ro',uri=True) as db:
        for k,line in db.execute('select md,line from done'):
            raw=np.array(line.split('\t')[3:39],float).reshape(6,3,2)[:,:,0]
            change=np.diff(raw*c[0]+((speed[ix[k]]**model['power'])@c[1:])[None,:],axis=1)
            n+=change.size;decl+=sum(np.ravel(change)<-1e-10);worst=min(worst,float(change.min()))
    assert decl==0 and n==76200
    err=float(abs(native-z).max())
    assert err<1e-9 and (native[:,5:]==d['base'][:,5:]).all()
    out=dict(n=len(z),cpp_python_max_difference=err,full_raw_bms=direct(own,private,model,d,z),
             original_layout_real_charts=len(d['md']),original_layout_speed_pairs=int(delta.size),
             minimum=float(delta.min()),layout_6_real_charts=6350,layout_6_pairs=n,layout_6_declines=int(decl),
             unchanged_axes=['STAMINA','SCRATCH','SOF-LAN'],synthetic=synthetic(private,own,model))
    write(own/'audit.json',out)
    print(json.dumps({k:v for k,v in out.items() if k!='synthetic'},ensure_ascii=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    run(p.parse_args().private.resolve())
