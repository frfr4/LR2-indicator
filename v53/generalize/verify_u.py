"""Standard-library checks on the complete public U archive and its adoption decision."""
from collections import Counter, defaultdict
import gzip
import hashlib
import math
from statistics import fmean
from audit_u import read, load_json, main as histories, HERE, OUT
from install_u import cache_table
from coverage_u import report as coverage


def charts(path):
    data = gzip.decompress(path.read_bytes())
    rows = [row.split() for row in data.decode().splitlines()]
    table = {row[0]: row for row in rows}
    assert len(rows) == len(table) == 6238
    return table, hashlib.sha256(data).hexdigest()


def catalog():
    native = load_json('native.json')
    assert native['cache'] == cache_table()
    assert native['native_vs_packed_max'] < 1e-7 and native['native_vs_original_max'] < 1e-5
    assert native['speed_pairs'] == 5670 and native['speed_reversals'] == native['display_differences'] == 0
    s, _ = charts(HERE.parent / 'fingering/results/charts-v53s.tsv.gz')
    u, digest = charts(OUT / 'charts-v53u.tsv.gz')
    assert list(s) == list(u) and digest == native['catalog_sha256']
    lamps = read('lamps.tsv.gz')
    by = {r['md5']: r for r in lamps}
    assert len(lamps) == len(by) == native['clocks'] == 2835
    assert set(by) <= set(s) and len(u) == native['charts']
    assert Counter(r['development'] for r in lamps) == {'0': 808, '1': 2027}
    assert Counter(r[-1] for r in u.values()) == {'timed': 2640, 'summary': 3598}
    for key, row in u.items():
        assert len(row) == 15 and row[:12] == s[key][:12] and row[-1] == s[key][-1]
        assert all(math.isfinite(float(v)) for v in row[1:-1])
        if key not in by:
            assert row == s[key] and row[-1] == 'summary'
        else:
            for tag, chart in [('S', s), ('U', u)]:
                assert [float(by[key][tag+'_'+c]) for c in ['hard', 'easy']] == list(map(float, chart[key][12:14]))
    assert {k for k,r in by.items() if float(r['U_easy']) > float(r['U_hard'])} == {
        r['md5'] for r in read('inversions.tsv')}
    speed = gzip.decompress((HERE.parent / 'rounds/results/speed_input.tsv.gz').read_bytes())
    assert hashlib.sha256(speed).hexdigest() == '6619ef45e0bc4dd24bb48f5ba83e52089473655ab18ccac70131ee5c632354ad'
    rows = [line.split() for line in speed.decode().splitlines()]
    assert [r[0] for r in rows] == list(by)
    for r in rows:
        assert len(r) == 7
        for start in (1, 2):
            slow, normal, fast = map(float, r[start::2])
            assert 0. <= slow <= normal <= fast and math.isfinite(fast)
    print('6,238 rows, all radar scores and 3,403 clockless rows unchanged.', digest)
    return [r for r in lamps if r['development'] == '0']


def decision(held):
    comparisons = {}
    for row in read('lamp_errors.tsv'):
        if row['outside_group'] != 'all':
            continue
        name = row['lamp']
        cols = name.lower().split('-')
        group = [r for r in held if all(r['reference_'+c] != 'NA' for c in cols)]
        assert len(group) == int(row['n'])
        def value(r, model):
            return sum((1-2*i)*round(100*float(r[model+'_'+c])) for i,c in enumerate(cols))
        for model in ['S', 'U']:
            errors = [abs(value(r, model) - value(r, 'reference')) for r in group]
            assert round(fmean(errors)/100, 5) == float(row[model+'_mae'])
            if len(cols) == 1:
                inside = sum(e < (30 if value(r, 'reference') < 2500 else 20)
                             and value(r, 'reference') <= 2800 for e,r in zip(errors, group))
                assert inside == int(row[model+'_strict'])
        comparisons[name+'_mae'] = [float(row[k+'_mae']) for k in ('S', 'U')]
    for name, sub in [('players', ''), ('unrated', '_unrated')]:
        baseline = read('../../rounds/results/'+name+'.tsv')
        check = [r for r in read(name+'.tsv') if r.get('group', 'all') == 'all']
        for r in check:
            prior, = [b for b in baseline if b['lamp'] == r['lamp'] and b.get('group','all') == 'all']
            assert all(r[k] == prior[k] for k in ['players', 'records', 'S_brier'])
            comparisons[r['lamp']+sub+'_brier'] = [float(r[m+'_brier']) for m in ('S','U')]
    result = load_json('decision.json')
    assert result['baseline'] == 'S' and result['candidate'] == load_json('frozen.json')['id']
    assert len(comparisons) == 7 and comparisons == result['comparison']
    worse = {key for key,(a,b) in comparisons.items() if b > a}
    assert set(result['larger_errors']) == worse and result['keep'] == ('S' if worse else 'U')
    for r in read('support.tsv'):
        if r['group'] == 'unrated' and r['records_per_chart'] == 'all':
            assert comparisons[r['lamp']+'_unrated_brier'] == [float(r[m+'_brier']) for m in ('S','U')]
    sample = read('proxy_check.tsv')
    assert len(sample) == 30
    assert {(int(r['draw']), r['target']) for r in sample} == {
        (i,t) for i in range(1,11) for t in ['easy', 'hard', 'gap']}
    print('Seven comparisons verified. Kept', result['keep'], 'larger errors:', sorted(worse))


def controls():
    by = defaultdict(list)
    for r in read('total.tsv'):
        by[r['case']].append(r)
        if int(r['TOTAL']) < 50:
            assert float(r['EASY']) == -1.
    assert len(by) == 26 and sum(len(v)-1 for v in by.values()) == 1401
    for case in by.values():
        for a,b in zip(case, case[1:]):
            assert int(a['TOTAL']) < int(b['TOTAL'])
            assert int(a['TOTAL']) < 50 or float(a['EASY']) >= float(b['EASY'])
            assert float(a['HARD']) >= float(b['HARD'])
            assert a['poor'] != b['poor'] or a['HARD'] == b['HARD']
    base, new = read('../../fingering/results/controls.tsv'), read('controls.tsv')
    assert len(base) == len(new) == 582
    cases = defaultdict(dict)
    for s,u in zip(base, new):
        assert all(s[k] == u[k] for k in s if not k.startswith('S_'))
        assert all(math.isfinite(float(u['U_'+c])) for c in ['easy','hard'])
        cases[u['case']][u['order']] = u
    orders = {'1234567','7654321','1357246','6427531','1324657','7564231'}
    assert len(cases) == 97 and all(set(d) == orders for d in cases.values())
    series = defaultdict(list)
    for name, data in cases.items():
        if '_' in name:
            pattern, bpm = name.rsplit('_', 1)
            for order,r in data.items():
                series[pattern, order].append((int(bpm), r))
    assert len(series) == 78
    for rows in series.values():
        rows.sort()
        assert [k for k,_ in rows] == [75,100,125,150,175,200,240]
        for key in ['JACK', 'CHORD', 'kb', 'controller']:
            assert all(float(a[key]) <= float(b[key])+1e-8 for (_,a),(_,b) in zip(rows,rows[1:]))
    print('1,401 TOTAL pairs, 582 layout cases, 468 adjacent speed pairs passed.')


if __name__ == '__main__':
    histories()
    decision(catalog())
    assert coverage() == (OUT / "coverage.tsv").read_text(encoding="utf-8")
    controls()
