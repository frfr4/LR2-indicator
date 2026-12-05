"""Private-only extraction of fixed distributional features; never reads targets."""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import time
import numpy as np

HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def transform(raw,mode):
    # n, mode, order, device, gauge, mean/fourth/sd
    if mode not in (0,1):raise ValueError('mode')
    x=raw.reshape(-1,2,6,2,2,3)[:,mode]
    if not np.isfinite(x).all() or not (x>=0).all():raise ValueError('Uncomputed or invalid mode')
    mean=x[...,0].mean(1)
    fourth=(x[...,1]**4).mean(1)**.25
    within=(x[...,2]**2).mean(1)**.5
    between=((x[...,0]-mean[:,None])**2).mean(1)**.5
    v=np.log1p(np.stack([mean,fourth,within,between],axis=-1))
    return [v[:,:,g,:].reshape(len(raw),8) for g in range(2)]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('prepared',type=Path);p.add_argument('native',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--paths',type=int,default=16);p.add_argument('--ratio',type=float,default=1.05)
    p.add_argument('--workers',type=int,default=4);p.add_argument('--sample',type=int,default=0)
    p.add_argument('--mode-mask',type=int,choices=(1,2,3),default=3)
    a=p.parse_args();a.out=a.out.resolve()
    if a.out.is_relative_to(HERE.parents[2]):raise ValueError('Raw extraction and features must stay outside the repository')
    a.out.mkdir(parents=True,exist_ok=True)
    with np.load(a.prepared/'s_inputs.npz',allow_pickle=False) as d:
        # The archive contains other fields, but only identity, physical rank,
        # and physical head count are loaded; no label or title is inspected.
        allmd=d['md'];physical=d['L'];ranks=physical[:,37].astype(int)
        headcount=physical[:,30].astype(int)
    wanted=np.arange(len(allmd))
    if a.sample:
        wanted=np.argsort(headcount)[np.linspace(0,len(allmd)-1,a.sample).astype(int)]
        wanted.sort()
    md=allmd[wanted];selected=set(md)
    ranksfile=a.out/'ranks.tsv'
    ranksfile.write_text(''.join(f'{key}\t{rank}\n' for key,rank in zip(allmd,ranks)))
    source=HERE/'extract_absorbing.cpp';binary=a.out/'extract_absorbing'
    command=['c++','-std=c++17','-O3','-I',str(a.native/'LR2/chart_radar'),'-I',str(a.native/'dep/sqlite'),str(source),'-o',str(binary)]
    subprocess.run(command,check=True)
    computed=[name for mode,name in enumerate(['independent','cluster']) if a.mode_mask&(1<<mode)]
    config={'schema':'gaugefit-absorbing-3','paths':a.paths,'ratio':a.ratio,'mode_mask':a.mode_mask,
        'clock_sha256':sha(a.prepared/'clocks'),'rank_sha256':sha(ranksfile),
        'extractor_sha256':sha(source),'header_sha256':sha(HERE/'absorbing.hpp'),
        'transform_sha256':sha(__file__),'binary_sha256':sha(binary),
        'hand_header_sha256':sha(a.native/'LR2/chart_radar/hands_s.hpp'),
        'ending_header_sha256':sha(HERE/'../../endingstudy/ending.hpp'),
        'gauge_header_sha256':sha(a.native/'LR2/chart_radar/gauge47.hpp'),
        'charts':len(md),'heads':int(headcount[wanted].sum()),'worker_count':a.workers,
        'actual_total_used':False,'targets_loaded':False,'actual_fits':0,
        'columns_per_lamp':8,'raw_columns':144,'context_rotation':True,
        'computed_modes':computed,'uncomputed_raw_fields':'NaN; no feature NPZ is produced'}
    fingerprint=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
    run=a.out/fingerprint[:16];run.mkdir(exist_ok=True)
    (run/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    shards=[run/f'input-{i}.clocks' for i in range(a.workers)]
    streams=[x.open('w') for x in shards];found=[]
    with (a.prepared/'clocks').open() as clocks:
        for line in clocks:
            key=line.split(None,1)[0]
            if key in selected:
                streams[len(found)%len(streams)].write(line);found.append(key)
    for stream in streams:stream.close()
    assert found==md.tolist(), 'clock identity/order mismatch'
    def execute(i):
        result=run/f'raw-{i}.tsv';log=run/f'time-{i}.json'
        if not result.exists():
            temp=result.with_suffix('.partial')
            with shards[i].open('r') as inp,temp.open('w') as out,log.open('w') as err:
                subprocess.run([str(binary),str(ranksfile),str(a.paths),str(a.ratio),str(a.mode_mask)],stdin=inp,stdout=out,stderr=err,check=True)
            temp.replace(result)
        return i,json.loads(log.read_text())
    started=time.monotonic()
    print(json.dumps({'status':'extracting','charts':len(md),'paths':a.paths,'ratio':a.ratio,'run':str(run)}),flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as executor:
        stats=list(executor.map(execute,range(a.workers)))
    joined={}
    for i,_ in stats:
        for line in (run/f'raw-{i}.tsv').read_text().splitlines():
            key,*row=line.split('\t');assert key not in joined;joined[key]=np.array(row,float)
    assert set(joined)==selected
    raw=np.stack([joined[key] for key in md]);assert raw.shape==(len(md),144)
    for mode in range(2):
        part=raw[:,72*mode:72*(mode+1)]
        if a.mode_mask&(1<<mode):assert np.isfinite(part).all() and (part>=0).all()
        else:assert np.isnan(part).all()
    with (run/'raw.tsv').open('w') as out:
        for key,row in zip(md,raw):out.write(key+'\t'+'\t'.join(format(x,'.17g') for x in row)+'\n')
    np.savez(run/'raw.npz',md=md,raw=raw)
    feature_hashes={}
    for mode,name in enumerate(['independent','cluster']):
        if not a.mode_mask&(1<<mode):
            if (run/(name+'.npz')).exists():raise ValueError('Unexpected uncomputed feature file')
            continue
        easy,hard=transform(raw,mode)
        np.savez(run/(name+'.npz'),md=md,easy=easy,hard=hard)
        feature_hashes[name+'_npz_sha256']=sha(run/(name+'.npz'))
    report={**config,'run_fingerprint':fingerprint,'elapsed_seconds':time.monotonic()-started,
        'shards':[value for _,value in stats],
        'joined_md_sha256':hashlib.sha256('\n'.join(md).encode()).hexdigest(),
        'raw_sha256':sha(run/'raw.tsv'),**feature_hashes}
    (run/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    (a.out/'latest.json').write_text(json.dumps({'run':str(run),**report},indent=2)+'\n')
    print(json.dumps({'status':'complete','run':str(run),'charts':len(md),'elapsed_seconds':report['elapsed_seconds']}),flush=True)

if __name__=='__main__':main()
