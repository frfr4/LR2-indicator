"""동결한 네 예측을 한 번씩 읽어 신규 원곡과 지목된 해설 사례를 구분해 검산한다."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import numpy as np

from evaluate import TRACKS, predictions, save_once, sha, table
from evidence import AXES, compare_labels, paired
from panels import peak


def group_tech(keys,base,model,family):
    keys=sorted(set(keys))
    ranks=lambda m:np.array([1+np.sum(m[k]>m[k][1]) for k in keys],dtype=float)
    a,b=ranks(base),ranks(model)
    g=[family[k] for k in keys]
    # JSON 객체 키는 재개할 때도 문자열이므로 순위 분포도 같은 형태로 보존한다.
    return {'charts':len(keys),'families':len(set(g)),'rank_S':dict(Counter(str(int(x)) for x in a)),
            'rank_candidate':dict(Counter(str(int(x)) for x in b)),'tech_first':paired(a==1,b==1,g),
            'tech_top3':paired(a<=3,b<=3,g),'reciprocal_rank':paired(1/a,1/b,g)}


def compare(private):
    p=private/'radarlearn-20261204'
    d=p/'data/external'
    st=p/'validation'
    fixed=json.loads((st/'sealed.json').read_bytes())
    rows=table(d/'charts.tsv')
    family={r['md5']:r['family'] for r in rows}
    role={r['md5']:r['role'] for r in rows}
    old_crosswalk=table(d/'old-crosswalk.tsv')
    novel={k for k in family if role[k]=='external_confirm'}
    examples={k for k in family if role[k]=='example_eval'}
    assert set(family[k] for k in novel).isdisjoint(r['family'] for r in old_crosswalk)
    assert set(family[k] for k in novel).isdisjoint(family[k] for k in examples)
    assert all(not r['old_families'] for r in rows if r['role']=='external_confirm')
    native=table(d/'native.tsv')
    base={r['md5']:np.array([float(r['axis_'+a.lower().replace('-','')]) for a in AXES]) for r in native}
    assert len(base)==len(rows)==768 and set(base)==set(family)
    raw_source=table(d/'physical.tsv')
    assert len(raw_source)==len(base) and {r['md5'] for r in raw_source}==set(base)
    relative = table(d/'physical-relative.tsv')
    assert [r['md5'] for r in relative] == [r['md5'] for r in raw_source]
    for r in relative:
        assert hashlib.md5((d/r['bms']).read_bytes()).hexdigest()==r['md5']
    models={'S':base}
    evidence_path=p/'data/external-notes/evidence.tsv'
    registry={'source':{n:sha(d/n) for n in ('physical.tsv','native.tsv','charts.tsv','old-crosswalk.tsv')},
              'evidence':sha(evidence_path),'roster':{}}
    for name,modifiable in TRACKS.items():
        folder=p/name
        model=folder/'frozen.json'
        assert sha(model)==fixed[name]['frozen_sha256']
        path=folder/'external-predictions.tsv'
        models[name]=predictions(path,base,modifiable)
        registry['roster'][name]={'frozen_sha256':sha(model),'predictions_sha256':sha(path)}
    for phase in ('external_confirm','example_eval'):
        for f in ('labels','hard'):
            registry['source'][phase+'/'+f]=sha(d/phase/(f+'.tsv'))
    save_once(st/'external-sealed.json',registry)
    notes=table(evidence_path)
    intercept,slope=json.loads((st/'comparison.json').read_bytes())['ruler_intercept_slope']
    results={}
    for name,model in models.items():
        panels={}
        for phase in ('external_confirm','example_eval'):
            labels=table(d/phase/'labels.tsv')
            assert all(role[r['md5']]==phase for r in labels)
            panels[phase]=compare_labels(labels,base,model,family)
            hard_rows=table(d/phase/'hard.tsv')
            assert all(role[r['md5']]==phase for r in hard_rows)
            targets={r['md5']:intercept+slope*float(r['hard']) for r in hard_rows}
            panels[phase]['train_only_ruler_peak']=peak(targets,base,model,family)
        strong=[r for r in notes if r['md5'] in examples and r['role']=='strong']
        panels['named_tech_observations']={}
        for scope,bag in [('all_strong',strong),('named_chart',[r for r in strong if r['scope']=='named_chart']),
                          ('unspecified',[r for r in strong if r['scope']=='unspecified']),
                          ('listed_multiple',[r for r in strong if r['scope'] in ('listed_two','listed_three')])]:
            panels['named_tech_observations'][scope]=group_tech([r['md5'] for r in bag],base,model,family)
        results[name]=panels
    out={'charts':len(base),'charts_by_role':dict(Counter(role.values())),
         'families_by_role':{v:len({family[k] for k in role if role[k]==v}) for v in sorted(set(role.values()))},
         'results':results}
    save_once(st/'external-comparison.json',out)
    print(st/'external-comparison.json',sha(st/'external-comparison.json'))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path)
    compare(parser.parse_args().private.resolve())
