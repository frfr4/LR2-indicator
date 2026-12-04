"""비공개 원본 없이 등록된 개발 분모와 최종 판정의 집계 일관성을 검사한다."""
import json
from pathlib import Path

from run import CATEGORIES, HERE, LAMPS, MODELS, digest


def main():
    r = json.loads((HERE/'result.json').read_text())
    assert r['protocol_sha256'] == digest(HERE/'protocol.md')
    assert r['runner_sha256'] == digest(HERE/'run.py')
    assert r['charts'] == 1640 == sum(r['scope'].values())
    assert r['independent_external_charts'] == r['new_hyperparameter_searches'] == 0
    fits = 0
    gates = []
    for part in r['partitions'].values():
        assert len(part['folds']) == 4
        for fold in part['folds'].values():
            assert len(fold) == 4
            for model in fold.values():
                fits += model['fit']
                assert 0 <= model['design_rank'] <= min(model['columns'], model['rows'])
                assert 0 <= model['families'] <= model['rows']
                assert 0 <= model['outer_active_families'] <= model['outer_active_charts']
                assert (model['fit'] == 1) == (model['rows'] > 0)
        for lamp in LAMPS:
            metrics = part['metrics'][lamp]
            a = metrics['all']
            assert a['n'] == sum(metrics[c]['n'] for c in CATEGORIES)
            assert metrics['hold_any']['n'] == metrics['hold_zero']['n'] + metrics['hold_active']['n']
            m = a['models']
            improved = m['full']['sum_abs_cents'] < m['S']['sum_abs_cents']
            assert improved == part['submission_rules'][lamp+'_mae_improved']
            if lamp != 'gap':
                strict = m['full']['strict_hits'] >= m['S']['strict_hits']
                assert strict == part['submission_rules'][lamp+'_strict_preserved']
            for name in MODELS:
                assert m[name]['sum_abs_cents'] == sum(metrics[c]['models'][name]['sum_abs_cents'] for c in CATEGORIES)
            for name in CATEGORIES:
                if name != 'hold_active':
                    row = metrics[name]['models']
                    assert row['full'] == row['duration'] == row['S']
        gates.append(all(part['submission_rules'].values()))
    assert fits == r['actual_fits']
    assert all(gates) == r['eligible_for_external']
    print('LN 개발 2분할 분모·S 불변·적합 횟수·판정 검산 통과')


if __name__ == '__main__':
    main()
