"""Numerical controls only: physical-input sampling, no reference labels."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np
from prepare_absorbing import transform

HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def values(path):
    lines=[line.split('\t') for line in path.read_text().splitlines()]
    return np.array([x[0] for x in lines]),np.array([x[1:] for x in lines],float)
def distribution(x):
    a=np.asarray(x).ravel()
    return {key:float(value) for key,value in zip(['mean','median','p90','maximum'],[np.mean(a),*np.quantile(a,[.5,.9,1.])])}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prepared',type=Path);p.add_argument('native',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--sample',type=int,default=12);p.add_argument('--public',type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    flags=['c++','-std=c++17','-O3','-I',str(a.native/'LR2/chart_radar'),'-I',str(a.native/'dep/sqlite')]
    binary=a.out/'extract_absorbing';control=a.out/'controls_absorbing'
    subprocess.run([*flags,str(HERE/'extract_absorbing.cpp'),'-o',str(binary)],check=True)
    subprocess.run([*flags,str(HERE/'controls_absorbing.cpp'),'-o',str(control)],check=True)
    synthetic=json.loads(subprocess.check_output([str(control)],text=True))
    (a.out/'synthetic.json').write_text(json.dumps(synthetic,indent=2)+'\n')
    raw=np.array(synthetic['synthetic_raw'])[None]
    error=0.
    for mode,name in enumerate(['independent','cluster']):
        for gauge,lamp in enumerate(['easy','hard']):
            error=max(error,float(np.max(abs(transform(raw,mode)[gauge][0]-synthetic[f'synthetic_{name}_{lamp}']))))
    assert error<1.e-12
    with np.load(a.prepared/'s_inputs.npz',allow_pickle=False) as d:
        md=d['md'];physical=d['L']
    chosen=np.argsort(physical[:,30])[np.linspace(0,len(md)-1,a.sample).astype(int)]
    chosen.sort();selected=set(md[chosen])
    clock=a.out/'sample.clocks';rankfile=a.out/'ranks.tsv'
    rankfile.write_text(''.join(f'{key}\t{int(rank)}\n' for key,rank in zip(md,physical[:,37])))
    with (a.prepared/'clocks').open() as src,clock.open('w') as dst:
        for line in src:
            if line.split(None,1)[0] in selected:dst.write(line)
    summaries={};raws={}
    for paths,ratio in [(16,1.05),(32,1.05),(64,1.05),(16,1.025),(16,1.0125)]:
        tag=f'p{paths}-r{ratio}';out=a.out/(tag+'.tsv');log=a.out/(tag+'.json')
        with clock.open('r') as src,out.open('w') as dst,log.open('w') as err:
            subprocess.run([str(binary),str(rankfile),str(paths),str(ratio)],stdin=src,stdout=dst,stderr=err,check=True)
        keys,x=values(out);assert np.array_equal(keys,md[chosen]);raws[tag]=x;summaries[tag]=json.loads(log.read_text())
    comparisons={}
    for first,last in [('p16-r1.05','p32-r1.05'),('p32-r1.05','p64-r1.05'),('p16-r1.05','p64-r1.05'),('p16-r1.05','p16-r1.025'),('p16-r1.025','p16-r1.0125')]:
        b=raws[first];c=raws[last];groups={}
        for mode,name in enumerate(['independent','cluster']):
            for gauge,lamp in enumerate(['easy','hard']):
                bf=transform(b,mode)[gauge];cf=transform(c,mode)[gauge]
                # The first raw statistic is the mean sampled requirement.
                br=b.reshape(-1,2,6,2,2,3)[:,mode,:,:,gauge,0]
                cr=c.reshape(-1,2,6,2,2,3)[:,mode,:,:,gauge,0]
                groups[name+'_'+lamp]={'log_feature_abs_delta':distribution(abs(cf-bf)),
                    'mean_requirement_relative_abs_delta':distribution(abs(cr-br)/br),
                    'per_coordinate_log_delta_max':abs(cf-bf).max(0).tolist()}
        comparisons[first+'__'+last]=groups
    report={key:value for key,value in synthetic.items() if not key.startswith('synthetic_')}
    report.update({'schema':'gaugefit-absorbing-numerics-2','cpp_python_transform_max_abs':error,
        'original_charts':len(chosen),'original_heads':int(physical[chosen,30].sum()),
        'sampling':'12 evenly spaced positions in physical head-count order; no target access',
        'header_sha256':sha(HERE/'absorbing.hpp'),'extractor_sha256':sha(HERE/'extract_absorbing.cpp'),
        'check_script_sha256':sha(__file__),'clock_sample_sha256':sha(clock),
        'elapsed':summaries,'comparisons':comparisons,
        'capacity_definition':'first passing grid point after final observed failure, scanning to all-perfect; not exact breakpoint guarantee',
        'scope':'numerical feature stability; no fit, target error or real-player accuracy evaluation'})
    (a.out/'numerical-controls.json').write_text(json.dumps(report,indent=2)+'\n')
    if a.public:a.public.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':True,'charts':len(chosen),'report':str(a.out/'numerical-controls.json')}),flush=True)

if __name__=='__main__':main()
