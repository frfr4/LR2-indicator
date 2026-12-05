"""Post-audit native confirmation of the three speed anomalies and EASY/HARD case.

Selection depends only on already recorded failure predicates. This is not a new
accuracy panel, an independent confirmation set, or parameter fitting.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

from audit import AXES, EPS, load, sha, write

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path);p.add_argument('binary',type=Path)
    p.add_argument('public_output',type=Path);p.add_argument('private_output',type=Path)
    args=p.parse_args();a=args.private_output
    allrows=load(a/'unique-originals.json');pairs=load(a/'speed-pairs.json')
    speed_ids=sorted({r['md5'] for r in pairs if any(r['delta'][c]<-EPS for c in AXES)})
    order_ids=sorted({r['md5'] for r in allrows if r['gauge_unrounded_candidate'][0]>r['gauge_unrounded_candidate'][1]+EPS})
    assert len(speed_ids)==3 and len(order_ids)==1
    q=args.private_root/'jackcalibration-20261205'
    chart_inputs=load(q/'recovery-comparison/input.json')['charts']+load(q/'recovery-regression-native/input.json')['charts']
    paths={r['md5']:r for r in chart_inputs}
    conditions=[{'md5':md,'mode':'matrix','path':paths[md]['path'],'sha256':paths[md]['sha256']} for md in speed_ids]
    conditions += [{'md5':md,'mode':'totals','path':paths[md]['path'],'sha256':paths[md]['sha256']} for md in order_ids]
    build=load(args.public_output/'build.json')
    assert sha(args.binary)==build['binary_sha256']
    plan={'post_audit_diagnostic':True,'new_independent_validation':False,'actual_fits':0,
          'selection':'all rounded radar speed decrease originals plus all raw EASY greater than HARD originals',
          'binary_sha256':sha(args.binary),'conditions':conditions}
    write(a/'diagnostic-input.json',plan)
    def run(c):
        assert sha(c['path'])==c['sha256']
        r=subprocess.run([str(args.binary),'--'+c['mode'],c['path']],capture_output=True,text=True,check=True)
        f=a/(c['mode']+'-'+c['md5']+'.jsonl');f.write_text(r.stdout)
        data=[json.loads(line) for line in r.stdout.splitlines()]
        assert len(data)==(18 if c['mode']=='matrix' else 3)
        return c,data,sha(f)
    with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(run,conditions))
    speed=[];total=[];ledger=[]
    for c,rows,digest in results:
        ledger.append({'md5':c['md5'],'mode':c['mode'],'sha256':digest,'conditions':len(rows)})
        (speed if c['mode']=='matrix' else total).extend(rows)
    write(a/'diagnostic-ledger.json',ledger)
    before={(r['md5'],r['order'],r['rate']):r for f in (q/'recovery-comparison/cache'/
        load(q/'recovery-comparison/input.json')['build']['binary_sha256']/'matrix').glob('*.jsonl')
        for r in [json.loads(s) for s in f.read_text().splitlines()]}
    mismatch=0
    for r in speed:
        old=before[r['md5'],r['layout'],r['rate']]
        mismatch += (r['radar']!=old['candidate'] or r['gauge_unrounded']!=old['gauge_unrounded_candidate'])
    assert mismatch==0
    speed_rows=[]
    for md in speed_ids:
        chart=[r for r in speed if r['md5']==md]
        changes=[]
        for layout in sorted({r['layout'] for r in chart}):
            rr=sorted([r for r in chart if r['layout']==layout],key=lambda r:r['rate'])
            for lo,hi in zip(rr,rr[1:]):
                delta=[b-a for a,b in zip(lo['radar_before_final_rounding'],hi['radar_before_final_rounding'])]
                changes.append({'low':lo['rate'],'high':hi['rate'],'layout':layout,'delta':delta})
        identity=[r for r in chart if r['layout']=='1234567']
        speed_rows.append({'case':len(speed_rows)+1,'conditions':len(chart),
            'raw_speed_decreases':{c:sum(r['delta'][i]<-EPS for r in changes) for i,c in enumerate(AXES)},
            'worst_raw_drop':{c:max([0.]+[-r['delta'][i] for r in changes]) for i,c in enumerate(AXES)},
            'original_layout_reading_trace':[{'rate':r['rate'],'radar':r['radar'],
                'raw_radar':r['radar_before_final_rounding'],'reading':r['reading']} for r in identity]})
    total_trace=[]
    for r in sorted(total,key=lambda r:r['total']):
        total_trace.append({k:r[k] for k in ['total','heads','rank','duration','average_density','radar',
            'gauge_unrounded','gauge_prior_r','gauge_flags','neutral_actions','easy_cost','hard_cost','gauge_path']})
    result={'schema':'native-coherence-diagnostic-1','actual_fits':0,'native_processes':len(results),
        'conditions':len(speed)+len(total),'selection_is_posthoc_diagnosis':True,
        'source_model':'installed S plus accepted JACK recovery scope','archive_compared_conditions':len(speed),
        'archive_output_mismatches':mismatch,'separate_total_counterfactual_conditions':len(total),
        'input_sha256':sha(a/'diagnostic-input.json'),'ledger_sha256':sha(a/'diagnostic-ledger.json'),
        'binary_sha256':sha(args.binary),'speed_cases':speed_rows,'total_case_trace':total_trace,
        'note':'radar_before_final_rounding preserves all intermediate native cents rounding; it removes only the final display rounding.'}
    write(args.public_output/'diagnostic.json',result)
    print(json.dumps({'processes':len(results),'conditions':result['conditions'],'archive_mismatches':mismatch,
                      'raw_failures':[x['raw_speed_decreases'] for x in speed_rows],
                      'total_lamps':[[r['total'],r['gauge_unrounded']] for r in total_trace]},indent=2))

if __name__=='__main__':main()
