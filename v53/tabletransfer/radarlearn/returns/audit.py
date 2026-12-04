"""원본에서 새 C++ 특징을 속도마다 다시 계산하고 과거 합성과 동결식 일치를 확인한다."""
import argparse
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import numpy as np
from extract import AXES,HERE,rows,sha,write
from synthetic import PAIRS

def comparisons(values):
    delta=np.diff(values,axis=-1)
    return dict(pairs=delta.size,lower=int((delta<0).sum()),equal=int((delta==0).sum()),
                higher=int((delta>0).sum()),min_delta=float(delta.min()))
def verify(private):
    work=private/'radarlearn-20261204/returns';real=np.load(work/'real.npz'); keys=real['md5'].tolist()
    speed=real['speed'];groups=np.isfinite(speed[:,0,0,0]); pos={k:i for i,k in enumerate(keys)}
    paths=[private/'tabletransfer/charts',private/'identifiability-sources/charts',private/'identifiability-sources/external']
    wt=json.loads((work/'weights.json').read_text());actual=rows(work/'predictions.tsv')
    native=rows(private/'tabletransfer/native.tsv')
    base=json.loads((work/'frozen.json').read_text())
    if sha(work/'predictions.tsv')!=base['raw_prediction_sha256']:raise ValueError('동결 예측 변경')
    if any(a['md5']!=b['md5'] or any(float(a[x])!=float(b['axis_'+x.lower().replace('-','')]) for x in AXES if x!='JACK') for a,b in zip(actual,native,strict=True)):
        raise ValueError('JACK 이외 축 변경')
    import hashlib
    version=hashlib.sha256((sha(work/'audit')+sha(work/'weights.txt')+sha(work/'real.npz')).encode()).hexdigest()
    db=sqlite3.connect(work/f'audit-{version}.sqlite')
    db.execute('create table if not exists done(md text primary key,result text)')
    missing=[k for k in keys if not db.execute('select 1 from done where md=?',(k,)).fetchone()]
    for start in range(0,len(missing),32):
        chunk=missing[start:start+32];lines=[]
        for k in chunk:
            p=next(d/(k+'.bms') for d in paths if (d/(k+'.bms')).exists())
            if hashlib.md5(p.read_bytes()).hexdigest()!=k:raise ValueError('원본 변경')
            s=np.nan_to_num(speed[pos[k],:,:,0],nan=-1.).flatten()
            lines.append(str(p)+' '+' '.join(map(str,s))+'\n')
        result=subprocess.check_output([work/'audit',work/'weights.txt','real'],input=''.join(lines),text=True)
        batch=[(line.split('\t')[0],line) for line in result.splitlines()]
        if [k for k,_ in batch]!=chunk:raise ValueError('C++ 검산 누락')
        db.executemany('insert into done values(?,?)',batch);db.commit()
        if start%320==0:print('재검산',start+len(chunk),'/',len(missing),flush=True)
    field=np.array([db.execute('select result from done where md=?',(k,)).fetchone()[0].split('\t')[1:] for k in keys],float)
    value=field[:,:18].reshape(-1,6,3)
    weights=np.array(wt)
    py=speed[groups,:,:,0]*weights[0]
    for j in range(10):
        py+=real['x'][groups,:,j,None]*(np.array([.98,1.,1.02])**(1.65 if j%2 else 1.))[None,None,:]*weights[1+j]
    sys.path.insert(0,str(HERE.parents[2]/'fingering'))
    import layout_controls
    with tempfile.TemporaryDirectory() as tmp:
        cases=list(layout_controls.synthetic_charts(Path(tmp),[150]))
        result=subprocess.check_output([work/'audit',work/'weights.txt','synthetic'],
                                input=''.join(str(p)+'\n' for p in cases),text=True)
    cs=np.array([line.split('\t')[1:] for line in result.splitlines()],float)
    historical=comparisons(cs[:,:42].reshape(len(cases),6,7))
    syn=np.load(work/'synthetic.npz')
    idx={tuple(d):v for d,v in zip(syn['design'].tolist(),syn['matrix'])}
    tests={}
    for pair in PAIRS:
        diffs=[]
        for (role,n,g,kind),v in idx.items():
            if role=='audit' and kind==pair[0]:
                contrast=v-idx[role,n,g,pair[1]]
                diffs.append([contrast[0],contrast@weights])
        delta=np.array(diffs)
        tests[' vs '.join(pair)]={'n':len(delta),'S_pass':int((delta[:,0]>1e-10).sum()),
                                  'candidate_pass':int((delta[:,1]>1e-10).sum()),'min_candidate_margin_points':float(delta[:,1].min())}
    report=dict(native_origin_charts=len(keys),unmodified_axis_values=7*len(keys),new_s_raw_origin=int((~groups).sum()),
                prior_charts=int(groups.sum()),covered_all_layouts_rates=comparisons(value),prior_76200=comparisons(value[groups]),
                extra_70=comparisons(value[~groups]),synthetic_468=historical,direct_physical_scale_max_relative=float(field[:,-1].max()),
                python_cpp_max_abs_before_round=float(np.abs(py-value[groups]).max()),
                python_cpp_origin_max_abs_before_round=float(np.max(np.abs(value[:,0,1]-[float(r['JACK']) for r in actual]))),
                held_constructive=tests,native_sha256=base['native_sha256'],candidate_sha256=base['raw_prediction_sha256'],version=version)
    if report['covered_all_layouts_rates']['lower'] or historical['lower'] or historical['pairs']!=468 or report['python_cpp_max_abs_before_round']>1.e-6 or report['python_cpp_origin_max_abs_before_round']>1e-7:
        raise RuntimeError(json.dumps(report))
    write(work/'audit.json',report)
    print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);verify(p.parse_args().private)
