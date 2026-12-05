"""Freeze current original-clock feature inputs and compare the S baseline.

Original chart identities and per-chart observations are written privately.
The public summary includes only counts, fingerprints, and aggregate checks.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def load(p):return json.loads(Path(p).read_text())
def write(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix(p.suffix+'.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    temp.replace(p)

def matrix_controls(rows):
    groups=defaultdict(list)
    for row in rows:groups[row['chart'],row['layout']].append(row)
    pairs=[]
    for group in groups.values():
        ordered=sorted(group,key=lambda row:row['rate'])
        assert [row['rate'] for row in ordered]==[.98,1.,1.02]
        pairs.extend(zip(ordered,ordered[1:]))
    result={'adjacent_pairs':len(pairs),'measurements_already_in_collection':True}
    for name,field,index in [('jack','radar_before_final_rounding',3),
        ('chord','radar_before_final_rounding',4),('easy','gauge_unrounded',0),('hard','gauge_unrounded',1)]:
        delta=[b[field][index]-a[field][index] for a,b in pairs]
        result[name]={'decreases_before_rounding':sum(v< -1e-10 for v in delta),
                      'minimum_step_before_rounding':min(delta)}
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_root',type=Path);p.add_argument('binary',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--workers',type=int,default=4)
    a=p.parse_args();a.output=a.output.resolve()
    if a.output.is_relative_to(REPO):raise ValueError('private output must be outside Git')
    build=load(HERE/'build.json');binary_sha=sha(a.binary)
    assert binary_sha==build['binary_sha256']
    q=a.private_root/'jackcalibration-20261205'
    source_files=[q/'recovery-comparison/input.json',q/'recovery-regression-native/input.json',
                  a.private_root/'coherence-20261205/native/unique-originals.json']
    paths={r['md5']:r for f in source_files[:2] for r in load(f)['charts']}
    original_baseline={r['md5']:r for r in load(source_files[2])}
    assert len(original_baseline)==1007 and set(paths)==set(original_baseline)
    matrix_input=load(source_files[0])
    old_binary=matrix_input['build']['binary_sha256']
    matrix_baseline={(r['md5'],r['order'],r['rate']):r
        for f in (q/'recovery-comparison/cache'/old_binary/'matrix').glob('*.jsonl')
        for r in [json.loads(line) for line in f.read_text().splitlines()]}
    matrix_charts={r['md5']:r for r in matrix_input['matrix']}
    assert len(matrix_charts)==29 and len(matrix_baseline)==522
    cache=a.output/'cache'/binary_sha
    jobs=[('original',paths[k]) for k in sorted(paths)] + [('matrix',matrix_charts[k]) for k in sorted(matrix_charts)]
    plan={'binary_sha256':binary_sha,'build_sha256':sha(HERE/'build.json'),
          'source_sha256':{f.name+':'+str(i):sha(f) for i,f in enumerate(source_files)},
          'jobs':[{'mode':mode,**r} for mode,r in jobs]}
    write(a.output/'input.json',plan)
    start=time.monotonic()
    def run(job):
        mode,c=job;md=c['md5'];expected=1 if mode=='original' else 18
        original_sha=sha(c['path']);assert original_sha==c['sha256']
        out=cache/mode/(md+'.jsonl');meta=out.with_suffix('.meta.json');reused=False
        if out.exists() and meta.exists():
            m=load(meta)
            assert m['original_sha256']==original_sha and m['binary_sha256']==binary_sha
            assert m['output_sha256']==sha(out)
            reused=True
        else:
            command=[str(a.binary),*(['--matrix'] if mode=='matrix' else []),c['path']]
            result=subprocess.run(command,capture_output=True,text=True,check=True)
            out.parent.mkdir(parents=True,exist_ok=True);temp=out.with_suffix('.tmp')
            temp.write_text(result.stdout);temp.replace(out)
            write(meta,{'original_sha256':original_sha,'binary_sha256':binary_sha,
                        'output_sha256':sha(out),'conditions':expected})
        rows=[json.loads(line) for line in out.read_text().splitlines()]
        assert len(rows)==expected
        for r in rows:
            assert r['chart']==md and r['valid']
            assert len(r['easy_coordinates'])==len(r['hard_coordinates'])==163
            old=original_baseline[md] if mode=='original' else matrix_baseline[md,r['layout'],r['rate']]
            assert r['radar']==old['candidate'],(mode,md,'radar')
            assert r['gauge_unrounded']==old['gauge_unrounded_candidate'],(mode,md,'gauge')
            assert r['lamps']==old['lamps_candidate'],(mode,md,'lamps')
        return mode,md,rows,{'mode':mode,'chart':md,'reused':reused,'output_sha256':sha(out),'conditions':len(rows)}
    groups={'original':[],'matrix':[]};ledger=[]
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for i,(mode,md,rows,record) in enumerate(pool.map(run,jobs),1):
            groups[mode].extend(rows);ledger.append(record)
            if i%100==0:print(json.dumps({'processed_processes':i,'planned':len(jobs)}),flush=True)
    assert len(groups['original'])==1007 and len(groups['matrix'])==522
    bykey={r['chart']:r for r in groups['original']}
    for r in groups['matrix']:
        if r['layout']=='1234567' and r['rate']==1.:
            assert r==bykey[r['chart']],(r['chart'],'identity')
    for mode,rows in groups.items():write(a.output/(mode+'.json'),rows)
    write(a.output/'ledger.json',ledger)
    result={'schema':'gaugefit-original-feature-collection-1','new_model_fits':0,
        'originals':1007,'matrix_originals':29,'matrix_conditions':522,
        'native_processes_executed':sum(not r['reused'] for r in ledger),
        'native_conditions_executed':sum(r['conditions'] for r in ledger if not r['reused']),
        'cached_processes_reused':sum(r['reused'] for r in ledger),
        'binary_sha256':binary_sha,'input_sha256':sha(a.output/'input.json'),
        'ledger_sha256':sha(a.output/'ledger.json'),
        'saved_originals_sha256':sha(a.output/'original.json'),'saved_matrix_sha256':sha(a.output/'matrix.json'),
        'elapsed_seconds':time.monotonic()-start,'all_prior_SJ_outputs_exact':True,
        'matrix_identity_matches_original':29,'coordinates':{'easy':163,'hard':163,'base':73,'cost':3},
        'hands_shape':[6,2,6,10],'sequence_shape':[6,12],
        'speed_controls':matrix_controls(groups['matrix']),
        'new_independent_human_evaluations':0,'per_chart_outputs_are_private':True}
    write(HERE/'collection.json',result)
    print(json.dumps(result,indent=2),flush=True)

if __name__=='__main__':main()
