"""동결 두 계열의 수치·분모와 원본이 없는 합성 대조만 공개한다."""
import argparse
import csv
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def export(run,dest):
    cases=load(run/'synthetic.json')
    header=list(cases['cases'][0])
    with (dest/'controls.tsv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,header,delimiter='\t',lineterminator='\n')
        w.writeheader()
        w.writerows(cases.pop('cases'))
    out={'novel':load(run/'novel.json'),'synthetic':cases,'raw_S_checks':load(run/'s-check.json'),'speed':load(run/'speed.json'),'models':{}}
    for name in ('model','alternation'):
        data=load(run/(name+'-heldout-v3.json'))
        hist={}
        for tag,scope in [('all',data['historical']['all']),('expanded',data['historical_expanded']['all']),
                          ('outside_blind',data['historical']['outside_blind_families'])]:
            hist[tag]={k:scope[k] for k in ('S','candidate','peak')}
        blind={}
        for model in ('S','candidate'):
            b=data['blind30'][model]
            blind[model]={kind:{k:b[kind][k] for k in ('hits_and_denominators','single_axis','named_primary_in_top3')}
                          for kind in ('initial','revised_explicit')}
            blind[model]['same_display_permission']=b['with_permission_on_identical_display']
        key='JACK' if name=='model' else 'TECH'
        out['models'][key]={'receipt':data['receipt'],'changes':data['changes'],'blind30':blind,
                            'historical':hist,'length_evidence':data['length_evidence'],
                            'length_source_sha256':data['length_source_sha256']}
        for tag in ('confirm','confirm_expanded','confirm_isolated','external_confirm','example_eval'):
            out['models'][key][tag]=data[tag]
    dest.joinpath('results.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('validation',type=Path)
    p.add_argument('destination',type=Path,nargs='?',default=Path(__file__).resolve().parent)
    a=p.parse_args()
    export(a.validation,a.destination)
