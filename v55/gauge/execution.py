"""Publish the actual completed lamp-fit events, not intended model counts."""
from __future__ import annotations
import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    totals=Counter();phases={'initial_four':Counter(),'adaptive_fifth':Counter()};runs=[];rows=[]
    for path in sorted((HERE/'results').glob('*_split[01].json')):
        report=json.loads(path.read_text());root=args.private/'fits'/report['digest']
        events=json.loads((root/'fit-events.json').read_text());counts=Counter()
        phase='adaptive_fifth' if report['model']=='MOTION_SUPPORTED' else 'initial_four'
        for event in events:
            count=event['lamp_fits'];assert count==1
            role=event['role'];counts[role]+=count;totals[role]+=count;phases[phase][role]+=count
            completed=datetime.fromtimestamp(event['finished_ns']/1e9,timezone.utc).isoformat()
            rows.append([report['model'],phase,event['split'],event['fold'],event['gauge'],role,completed,report['digest']])
        assert sum(counts.values())==report['cumulative_executed_lamp_fits_including_R']
        runs.append(dict(model=report['model'],split=report['repeat'],phase=phase,
            completed_lamp_fits=dict(counts),checkpoint=report['digest'],prediction_sha256=report['prediction_sha256'],
            event_ledger_sha256=sha(root/'fit-events.json'),result_sha256=sha(path)))
    rows.sort(key=lambda row:row[6])
    out=io.StringIO();csv.writer(out,delimiter='\t',lineterminator='\n').writerows([
        ['model','phase','split','fold','gauge','role','completed_utc','checkpoint'],*rows])
    (HERE/'fit-ledger.tsv').write_text(out.getvalue())
    result=dict(schema='v55-gauge-actual-execution-ledger-1',actual_lamp_fits=sum(totals.values()),
        by_role=dict(totals),by_phase={key:dict(value) for key,value in phases.items()},
        unique_candidate_specifications=5,candidate_split_runs=10,baseline_S_split_runs=2,
        planned_initial_lamp_fits=120,actual_initial_lamp_fits=sum(phases['initial_four'].values()),
        extra_R_reproduction_reason='Ten additional unchanged R fits followed the pre-candidate protocol/source fingerprint amendment. They are not new candidate training.',
        planned_adaptive_lamp_fits=40,actual_adaptive_lamp_fits=sum(phases['adaptive_fifth'].values()),
        unit='One completed lamp model fit. Internal robust optimizer iterations and the EASY paired recovery head are not separately counted. Each candidate has2splits x5folds x2lamps =20.',
        completed_runs=runs,ledger_sha256=sha(HERE/'fit-ledger.tsv'),outside808_accuracy_evaluations=0,
        new_BEST_accuracy_evaluations=0,new_native_candidate_adoptions=0,windows_builds=0,source_sha256=sha(Path(__file__)))
    assert totals=={'S_reproduction':20,'R_reproduction':50,'candidate':100}
    (HERE/'execution.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({'actual_lamp_fits':result['actual_lamp_fits'],'by_role':result['by_role'],'by_phase':result['by_phase']}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);main(p.parse_args())
