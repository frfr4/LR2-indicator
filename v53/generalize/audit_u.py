"""Check the archived search and the frozen decision offline, before any final fit."""
import csv
import gzip
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import fmean

HERE = Path(__file__).resolve().parent
OUT = HERE / 'results'
FROZEN = 'e47bc78b4417416bd8497b25842a9480a1269f3a1844fdb37295d4767bfefe88'


def read(name):
    path = OUT / name
    with (gzip.open if path.suffix == '.gz' else open)(path, 'rt', encoding='utf-8') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def load_json(name):
    return json.loads((OUT / name).read_text(encoding='utf-8'))


def close(actual, expected, tol=1e-8):
    assert len(actual) == len(expected)
    assert all(abs(float(a) - b) <= tol for a, b in zip(actual, expected)), (actual, expected)


def selection():
    assert hashlib.sha256((OUT / 'frozen.json').read_bytes()).hexdigest() == FROZEN
    c = load_json('frozen.json')
    assert c['qualified'] and c['id'] == 'U15_00'
    rows = read('joint.tsv')
    assert len(rows) == 130 and len({r['id'] for r in rows}) == 130
    row, = [r for r in rows if r['id'] == c['id']]
    for key, value in c['params'].items():
        assert float(row[key]) == value
    for key in ['early', 'late', 'device']:
        assert float(row[key]) == c[key]
    close([row[k] for k in ['E', 'H', 'gap_share', 'R_share']], c['weights'])
    fields = list(row)[1:11]
    close([row[k] for k in fields], c['scores'])
    checks = read('confirm.tsv')
    for key, label in [('confirmation', c['id']), ('baseline', 'S')]:
        subset = [r for r in checks if r['id'] == label]
        assert sorted(int(r['repeat']) for r in subset) == [1, 2, 3]
        close([fmean(float(r[f]) for r in subset) for f in fields], c[key])
    return c


def history(name, frozen):
    rows = read(name + '_2000.tsv.gz')
    assert len(rows) == 6000
    head = list(rows[0])
    cut = head.index('loss')
    params, scores = head[2:cut], head[cut:-2]
    seen, loss = set(), {}
    for n in range(1, 2001):
        group = rows[3*n-3:3*n]
        for k, r in enumerate(group):
            assert (int(r['round']), int(r['candidate'])) == (n, k)
            assert all(math.isfinite(float(x)) for x in r.values())
            values = tuple(float(r[f]) for f in params)
            assert values not in seen
            seen.add(values)
            loss[n, k] = float(r['loss'])
        best = {(int(r['best_round']), int(r['best_candidate'])) for r in group}
        assert len(best) == 1
        winner, = best
        if n == 1:
            minimum = min(loss.values())
        else:
            minimum = min(minimum, *(loss[n, k] for k in range(3)))
        assert loss[winner] == minimum
    res = load_json(name + '_final.json')
    assert res['qualified'] is False
    finalist = res['choice']
    key = finalist['n'], finalist['k']
    selected = rows[3*(key[0]-1)+key[1]]
    assert all(float(selected[p]) == finalist['params'][p] for p in params)
    close([selected[f] for f in scores], finalist['scores'], 1e-9)
    tests = defaultdict(dict)
    for r in read(name + '_confirm.tsv'):
        pair = int(r['round']), int(r['candidate'])
        split = int(r['split'])
        assert split not in tests[pair]
        tests[pair][split] = [float(r[f]) for f in scores]
    if name != 'axis':
        base = tests.pop((0, 0))
        assert sorted(base) == [1, 2, 3]
        close([fmean(a) for a in zip(*base.values())], frozen['confirmation'])
        close(res['baseline'], frozen['confirmation'])
    assert len(tests) == 24 and key in tests
    assert max(loss[pair] for pair in tests) <= sorted(loss.values())[23]
    for pair, splits in tests.items():
        assert sorted(splits) == [1, 2, 3]
        avg = [fmean(a) for a in zip(*splits.values())]
        if pair == key:
            close(avg, finalist['avg'] if name == 'axis' else res['confirmation'])
        if name != 'axis':
            ref = frozen['confirmation']
            qualifies = (all(a <= b for a, b in zip(avg[1:6], ref[1:6]))
                         and sum(avg[7:]) <= sum(ref[7:]) and avg[0] < ref[0]
                         and sum(splits[i][0] < base[i][0] for i in base) >= 2)
            assert not qualifies
    if name == 'axis':
        s, a = read('axis_final.tsv')
        assert float(a['mae']) > float(s['mae']) and int(a['returns']) < int(s['returns'])
    print(name, '2000 x 3 unique settings, 24 x 3 confirmations, rejected', key)


def main():
    frozen = selection()
    for name in ('direct', 'lamp', 'axis'):
        history(name, frozen)
    print('Frozen for native replay:', frozen['id'], 'with S radar')


if __name__ == '__main__':
    main()
