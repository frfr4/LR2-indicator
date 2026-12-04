"""공개된 확률 지표, 분모, 비교 차이와 사전 판정을 검산한다."""
import json
from pathlib import Path
from math import isclose, isfinite

HERE = Path(__file__).resolve().parent
r = json.loads((HERE/'results.json').read_text())
a = json.loads((HERE/'audit.json').read_text())
assert (r['charts'],r['families'],r['new_hypotheses']) == (1640,1128,1)
assert a['unchanged'] and a['runs']==2 and a['flipped_records']>0
assert r['historical_external_charts'] == r['differing_game_star_predictions'] == 0
assert len(r['fold_panels'])==16 and sum(x['motif_fits'] for x in r['fold_panels'].values())==16
rules=[]
for gauge in ('easy','hard'):
    for panel in (0,1):
        p=r['results'][f'{gauge}-{panel}']
        assert 0<p['near']['n']<=p['all']['n']
        for group in p.values():
            assert 0<group['families']<=group['charts']<=1640
            for other in ('scalar','shuffled'):
                for key in ('brier','logloss'):
                    d=group['against'][other][key]
                    for prefix in ('','chart_'):
                        m=group['models']
                        assert isclose(m['motif'][prefix+key]-m[other][prefix+key],d[prefix+'delta'],abs_tol=1e-12)
                        lo,hi=d[prefix+'family95']
                        assert all(map(isfinite,(lo,hi))) and lo<=hi
        for d in p['all']['against'].values():
            rules.append(d['brier']['delta']<0 and d['logloss']['delta']<0 and d['brier']['family95'][1]<0)
assert r['transfer_gate']==all(rules)
print('양 게이지·양 패널의 분모, 손실 차이, 판정, BEST 반전 검산 통과')
