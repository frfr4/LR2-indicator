"""학습 순서와 무관하게 원본 S 결과, 연결 원곡 및 보호 원곡의 차단을 검산한다."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[2]
graph_families = runpy.run_path(str(V53/'tabletransfer/techgrip/verify.py'))['graph_families']
from cohort import Cohort

AXES = ('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
ROLES = ('train','select','confirm','legacy_eval','blind30')


def read(path, sep='\t'):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f,delimiter=sep))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(private, baseline):
    experiment = private/'radarlearn-20261204'
    data = experiment/'data'
    native = private/'tabletransfer/native.tsv'
    ledger = read(data/'charts.tsv')
    md = {r['md5'] for r in ledger}
    assert len(md)==len(ledger)==6420
    native_rows = read(native)
    assert md=={r['md5'] for r in native_rows}
    catalog=Cohort()
    old=read(private/'tabletransfer/splits.tsv')
    family=graph_families(old,catalog.keys,catalog.family)
    timed=read(private/'blind30-followup-20261204/techgrip/splits.tsv')
    cohorts={k:{r['md5'] for r in timed if r[k]=='1'} for k in ('held','arm','special','user')}
    cohorts['round1']={r['md5'] for r in read(V53/'review/round1.tsv')}
    cohorts['examples']={r['md5'] for r in read(V53/'independent/examples.tsv')}
    cohorts['earlier_external']={r['md5'] for r in json.loads((private/'coverage/sources.json').read_bytes())['charts']}
    cohorts['earlier_gauge']={r['md5'] for r in old if r['role'] not in ('historical_train','new_train')}
    key=read(V53/'tabletransfer/blind30/v53s.csv',',')
    blind={r['MD5'] for r in key}
    historical=set.union(*cohorts.values())
    blind_families={family[k] for k in blind}
    protected={family[k] for k in historical}
    validated=defaultdict(set)
    for r in ledger:
        k=r['md5']
        f=family[k]
        assert f==r['family']
        digest=hashlib.sha256(('OpenLR2/radarlearn/20261204/v1/'+f).encode()).digest()
        j=int.from_bytes(digest[:4],'big')%100
        expected='train' if j<70 else 'select' if j<85 else 'confirm'
        if f in blind_families:
            expected='blind30'
        elif f in protected:
            expected='legacy_eval'
        assert r['role']==expected and int(r['fold'])==int.from_bytes(digest[4:8],'big')%5
        assert (r['blind30']=='1')==(k in blind)
        validated[expected].add(f)
    for role in ROLES:
        assert read(data/role/'charts.tsv')==[r for r in ledger if r['role']==role]
        assert all(not(validated[role]&validated[other]) for other in ROLES if role!=other)
    result={'split_sha256':sha(data/'charts.tsv'),'native_sha256':sha(native),
            'charts_per_role':dict(Counter(r['role'] for r in ledger)),
            'families_per_role':{k:len(v) for k,v in validated.items()},
            'blind_same_md5_as_old428':len(cohorts['held']&blind),
            'blind_family_intersections_with_train_select_confirm':[len(blind_families&validated[k]) for k in ROLES[:3]],
            'historical_family_intersections_with_train_select_confirm':[len(protected&validated[k]) for k in ROLES[:3]]}
    if baseline:
        fresh=experiment/'validation/baseline/native.tsv'
        assert sha(fresh)==sha(native)
        state=json.loads((fresh.parent/'native-state.json').read_bytes())
        assert state['complete_rows']==len(ledger) and not state['failures']
        result['cpp_replay']={'rows':len(ledger),'chart_axis_cells':len(ledger)*8,
                              'gauge_cells':len(ledger)*2,'all_columns_byte_identical':True,
                              'native_probe_sha256':sha(fresh.parent/'probe')}
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    p.add_argument('--baseline',action='store_true')
    a=p.parse_args()
    print(json.dumps(run(a.private.resolve(),a.baseline),indent=2))
