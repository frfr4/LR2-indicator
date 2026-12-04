"""표준 라이브러리만으로 1·2차 학습 이력, 개발 선발, 회귀 집계를 대조한다."""
import csv
import gzip
import json
from pathlib import Path
from statistics import mean


ROOT=Path(__file__).resolve().parent/'results'


def read(name):
    path=ROOT/name
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))


def decision(rows,keys,base,model,fieldset):
    groups={}
    for r in rows:
        groups.setdefault(r['candidate'] if 'candidate' in r else r['model'],[]).append(r)
    assert all({int(v['split']) for v in subset}=={0,1,2} and len(subset)==3 for subset in groups.values())
    reference=groups[base]
    def summarize(subset):
        return {k:mean(float(r[k]) for r in subset) for k in fieldset}
    r=summarize(reference)
    scores={key:summarize(groups[key]) for key in keys}
    higher={'strict','high_25_28_strict'}
    def eligible(key):
        v=scores[key]
        improvements=sum(float(x['loss'])<float(y['loss']) for x,y in zip(groups[key],reference))
        return all(v[k]>=r[k] if k in higher else v[k]<=r[k] for k in fieldset) and improvements>=2
    passing=[k for k in keys if eligible(k)]
    winner=min(passing or keys,key=lambda k:scores[k]['loss'])
    assert sorted(passing)==sorted(model['passed']) and bool(passing)==model['dev_pass']
    assert winner==model['candidate']


def main():
    records=read('screen.tsv.gz')
    ids={(int(v['round']),int(v['trial'])) for v in records}
    assert len(records)==len(ids)==4096 and ids=={(r,k) for r in range(1,1025) for k in range(4)}
    params=[k for k in records[0] if k.startswith(('action_','price_'))]+['ridge','aux']
    assert len({tuple(v[k] for k in params) for v in records})==4096
    models=[json.loads((ROOT/p).read_text()) for p in ('model.json','exact_model.json')]
    first=read('confirm.tsv')
    keys=sorted({r['model'] for r in first if r['model'].startswith('r')})
    assert len(keys)==8
    fields=['loss','easy_mae','gap_mae','strict']
    decision(first,keys,'S',models[0],fields)
    second=read('exact_cv.tsv')
    names=sorted({r['candidate'] for r in second} - {'S','S_recovery'})
    assert len(names)==95
    decision(second,names,'S',models[1],fields+['p90','low_1_3_mae','high_25_28_mae','high_25_28_strict'])
    for model,report in zip(models,('native.json','exact_native.json')):
        result=json.loads((ROOT/report).read_text())
        assert model['weights_sha256']==result['weights_sha256']
        assert (result['native']['charts'],result['total_pairs'],result['finite_easy_pairs'],
                result['same_poor_hard_pairs'])==(2835,1401,1323,1269)
        assert result['native']['same_reference_easy_max_abs']<1e-6 and result['native']['hard_max_abs']==0.
    print('1차 4,096개와 2차 95개, 개발 3분할 선발, 네이티브·TOTAL 대조 일치')

if __name__=='__main__':
    main()
