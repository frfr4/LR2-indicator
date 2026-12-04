"""공개 수치와 분할·실제 적합 횟수를 표준 라이브러리만으로 대조한다."""
import csv
import gzip
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
r=json.loads((HERE/'result.json').read_text())
a=json.loads((HERE/'audit.json').read_text())
with gzip.open(HERE/'results.tsv.gz','rt') as f:
    trial=list(csv.DictReader(f,delimiter='\t'))
assert len(trial)==r['frozen']['configurations']==r['frozen']['unique_predictions']==6000
assert [(int(t['round']),int(t['index'])) for t in trial]==[(n,k) for n in range(1,2001) for k in range(3)]
assert len({t['oof_sha256'] for t in trial})==len(trial)
assert r['frozen']['actual_fold_fits']==6000*3*2+16*3*3*2
assert a['resumed_last_two_identical'] and a['trial_log_sha256']==r['frozen']['trial_log_sha256']
assert a['all_101_review_families_disjoint'] and a['historical_examples_disjoint']
assert r['data']['dev_user_primary']==0 and r['data']['dev_table_positives'][4]==0
assert r['real_speed_pairs']==2*r['data']['timed']==5670 and r['native_max_diff']<1.e-9
assert (r['controls']['base_layout_speed_pairs'],r['controls']['extra_layout_speed_pairs'])==(468,312)
for device in a['disjoint_grip_grid'].values():
    assert sum(row['positive'] for row in device.values())==sum(row['shapes'] for row in device.values())==105
old=r['score']['S']; candidate=r['score']['axisroles']
for key,n in [('historical428',428),('without_shared_families419',419),
              ('reference_disjoint252',252),('outside_development245',245)]:
    assert old['metrics'][key]['n']==candidate['metrics'][key]['n']==n
assert abs(old['metrics']['historical428']['mae']-55.23180862905593)<1.e-8
assert (old['review'],old['specialist'],old['returns'])==(97,293,381)
assert candidate['specialist']<old['specialist'] and candidate['returns']>old['returns']
assert r['decision']=='기각' and r['model']=='S'
print('레이더 2,000회차·6,000개 독립 예측, 2,835개 실제 시각, S 유지')
