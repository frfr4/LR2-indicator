"""Separate exact-source precision changes from model changes.

Also checks the three postfit precision-boundary originals selected before
this speed replay. No human targets, labels, new fitting, or network access.
"""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
EPS=1.e-9
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n')
def load(path):return [json.loads(line) for line in gzip.decompress(path.read_bytes()).splitlines() if line]
def replay(binary,rows):
    text=''.join(md+'\t'+'\t'.join(format(x,'.17g') for x in terms)+'\n' for md,terms in rows)
    result=subprocess.run([str(binary)],input=text,capture_output=True,text=True,check=True,timeout=180)
    parsed=[line.split() for line in result.stdout.splitlines()]
    if len(parsed)!=len(rows) or any(p[0]!=r[0] for p,r in zip(parsed,rows)):raise ValueError('Runtime replay order differs')
    return [list(map(float,p[1:])) for p in parsed]

def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError('Individual measurements stay private')
    snapshot=HERE/'source-native-catalogue-partial.json';manifest=json.loads(snapshot.read_text())
    actual_path=private/'actual-native-partial-candidate.jsonl.gz'
    if sha(actual_path)!=manifest['private_output_sha256']['candidate']:raise ValueError('Fixed actual-native snapshot changed')
    clock_path=private/'source-eight.jsonl.gz';clock={r['id']:r for r in load(clock_path)}
    actual={r['id']:r for r in load(actual_path)}
    if len(actual)!=1491 or len(clock)!=2835 or not set(actual)<=set(clock):raise ValueError('Precision comparison scope changed')
    build=json.loads((private/'catalogue-build/build.json').read_text());binary=private/'catalogue-build/catalogue-replay'
    if sha(binary)!=build['binary_sha256'] or any(sha(Path(p))!=s for p,s in build['dependencies'].items()):raise ValueError('Compiled runtime inputs changed')
    ids=sorted(actual);inputs=[]
    for md in ids:inputs.extend(((md,clock[md]['features']),(md,actual[md]['features8'])))
    values=replay(binary,inputs);differences=[]
    for j,md in enumerate(ids):differences.append({'id':md,'actual_minus_archived_clock_JCT_raw_then_display':[values[2*j+1][k]-values[2*j][k] for k in range(6)]})
    write(private/'precision-clock-native-differences.json',differences)
    selection_path=private/'precision-boundary-selected.json';selection=json.loads(selection_path.read_text())
    chosen={r['id'] for r in selection['rows']}
    matrix_path=private/'precision-boundary-matrix.jsonl';rows=[json.loads(line) for line in matrix_path.read_text().splitlines() if line]
    if len(rows)!=108 or len(chosen)!=3 or {r['id'] for r in rows}!=chosen:raise ValueError('Boundary diagnostic scope differs')
    scores=replay(binary,[(r['id'],r['features8']) for r in rows]);groups=defaultdict(dict)
    for row,result in zip(rows,scores):
        key=(row['id'],row['layout']);rate=row['rate']
        if rate in groups[key] and groups[key][rate]!=result:raise ValueError('Device views unexpectedly have different native terms')
        groups[key][rate]=result
    drops=[0]*6;maximum=[0.]*6;pairs=0
    for group in groups.values():
        if set(group)!={.98,1.,1.02}:raise ValueError('Incomplete speed triplet')
        for a,b in ((.98,1.),(1.,1.02)):
            pairs+=1
            for j in range(6):
                d=group[a][j]-group[b][j];drops[j]+=d>EPS;maximum[j]=max(maximum[j],d)
    if drops[0] or drops[3]:raise ValueError('JACK speed decrease in precision-boundary original')
    report={'schema':'v57-original-precision-boundary-validation-1','actual_native_snapshot_sha256':sha(snapshot),
        'actual_originals':1491,'public_original_denominator':2640,'unavailable_originals':1149,
        'comparison':'Same R5 runtime coefficients, exact original BMS terms versus the retained microsecond source-clock terms',
        'fields':['JACK_raw','CHORD_raw','TECH_raw','JACK_display','CHORD_display','TECH_display'],
        'different_counts':[sum(r['actual_minus_archived_clock_JCT_raw_then_display'][j]!=0. for r in differences) for j in range(6)],
        'maximum_absolute_difference':[max(abs(r['actual_minus_archived_clock_JCT_raw_then_display'][j]) for r in differences) for j in range(6)],
        'postfit_boundary_diagnostic':{'selection':'Three largest absolute JACK precision differences among the then-completed 1487 originals; computational diagnostic only',
            'new_human_teaching_targets':0,'originals':3,'layouts':6,'rates':[.98,1.,1.02],'device_views':2,'device_rows':108,
            'unique_native_conditions':54,'unique_native_speed_pairs_per_axis':pairs,'raw_and_display_decrease_counts_JCT':drops,
            'maximum_decrease_JCT_raw_then_display':maximum,'arithmetic_tolerance':EPS,'JACK_passed':True,
            'selection_private_sha256':sha(selection_path),'matrix_private_sha256':sha(matrix_path)},
        'private_difference_sha256':sha(private/'precision-clock-native-differences.json'),
        'actual_native_output_sha256':sha(actual_path),'archived_source_clock_output_sha256':sha(clock_path),
        'runtime_binary_sha256':sha(binary),'runtime_coefficients_sha256':sha(REPO/'v57/runtime/return_balance_weights_v57.hpp'),
        'runner_sha256':sha(Path(__file__)),'model_fits':0,'new_labels_opened':0,'network_requests':0,'Windows_builds':0,
        'interpretation':'Archive role results are not automatically exact-BMS role results. Re-evaluate available original roles separately; keep missing coverage explicit.'}
    write(HERE/'precision-validation.json',report)
    print(json.dumps({'actual_originals':1491,'precision_maximum':report['maximum_absolute_difference'],'speed_pairs':pairs,'speed_decreases':drops,'report_sha256':sha(HERE/'precision-validation.json')}))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('private',type=Path);main(parser.parse_args())
