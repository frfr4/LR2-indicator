"""비공개 원본 없이도 두 연구의 설정별 대장·동결 지문과 실물 검증 분모를 확인한다."""
import csv
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE/name).read_bytes())


def records(name):
    with (HERE/name).open() as f:
        return list(csv.DictReader(f,delimiter='\t'))


def sha(name):
    return hashlib.sha256((HERE/name).read_bytes()).hexdigest()


def main():
    jack=read('model/decision.json')
    repair=read('model/boundary-revision.json')
    tech=read('alternation/frozen.json')
    ledger=records('alternation/attempts.tsv')
    assert sha('model/settings.tsv')==jack['settings_sha256']
    for folder in ('model','model/preboundary'):
        trials=records(folder+'/settings.tsv')
        assert len(trials)==len({(r['mode'],r['id']) for r in trials})==96
        assert sha(folder+'/settings.tsv')==read(folder+'/decision.json')['settings_sha256']
    assert len(ledger)==len({r['number'] for r in ledger})==tech['settings']==36
    assert len({r['coefficients'] for r in ledger})==tech['distinct_final_fits']==36
    assert sha('alternation/fit.py')==tech['inputs']['fit.py']
    assert sha('alternation/protocol.md')==tech['inputs']['protocol.md']
    assert jack['oof_fits']+jack['full_train_fits']+tech['fits']==624
    assert repair['corrected_actual_refits']==360 and repair['new_hypotheses']==0
    assert read('counterfactual/results.json')['charts']==48
    assert read('cases.json')['common_feature_checks']['scalar_checks']==600
    assert read('sources/additional-summary.json')['disjoint_families']==13
    audit=read('alternation/audit.json')['cpp']
    assert sum(p['rows'] for p in audit.values())==7188
    assert sum(p['unchanged'] for p in audit.values())==50316
    assert audit['catalog']['predictions_sha256']==tech['predictions_sha256']
    print('132개 명세·최초 624회·정밀도 수정 360회·실물 7,188개·동수 대조 48원곡·추가 13원곡 공개 집계 일치')

if __name__=='__main__':
    main()
