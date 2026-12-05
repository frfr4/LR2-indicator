"""Audit fixed native JACK-study caches without treating predictions as truth.

python -B v53/coherence/native/audit.py PRIVATE_ROOT PUBLIC_OUTPUT PRIVATE_OUTPUT
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics

AXES = ['NOTES', 'TECH', 'DELAY', 'JACK', 'CHORD', 'STAMINA', 'SCRATCH', 'SOF-LAN']
BINARY = '030f6d7a2e9ea6fa0b593aa46c7afe2b7de550487245495f3ff547dba538e99f'
EPS = 1e-9


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(p):
    return json.loads(Path(p).read_text())


def write(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def dist(xs):
    xs = sorted(xs)
    if not xs:
        return {'n': 0}
    def q(p):
        x = (len(xs) - 1) * p
        lo, hi = math.floor(x), math.ceil(x)
        return xs[lo] * (hi - x) + xs[hi] * (x - lo) if hi != lo else xs[lo]
    return dict(n=len(xs), min=xs[0], p05=q(.05), p25=q(.25), median=q(.5),
                p75=q(.75), p95=q(.95), max=xs[-1], mean=statistics.mean(xs))


def ranks(xs):
    out = [0.] * len(xs)
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    a = 0
    while a < len(xs):
        b = a + 1
        while b < len(xs) and xs[order[b]] == xs[order[a]]:
            b += 1
        for k in range(a, b):
            out[order[k]] = (a + b - 1) / 2
        a = b
    return out


def corr(xs, ys):
    xs, ys = ranks(xs), ranks(ys)
    mx, my = statistics.mean(xs), statistics.mean(ys)
    xx = sum((v - mx) ** 2 for v in xs)
    yy = sum((v - my) ** 2 for v in ys)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(xx * yy) if xx and yy else None


def band(x):
    if x < 1: return 'below1'
    if x <= 3: return '1to3'
    if x <= 5: return 'above3to5'
    if x <= 12: return 'above5to12'
    if x <= 20: return 'above12to20'
    if x <= 24: return 'above20to24'
    if x <= 26: return 'above24to26'
    return 'above26'


def channel(r, c):
    if c in AXES: return r['candidate'][AXES.index(c)]
    if c == 'JACK_raw': return r['candidate_jack_unrounded']
    if c == 'EASY_raw': return r['gauge_unrounded_candidate'][0]
    if c == 'HARD_raw': return r['gauge_unrounded_candidate'][1]
    if c == 'EASY': return r['lamps_candidate'][0]
    if c == 'HARD': return r['lamps_candidate'][1]
    if c == 'radar_max': return max(r['candidate'])
    raise KeyError(c)


def archive(private):
    p = private / 'jackcalibration-20261205/recovery-comparison'
    manifest = load(p / 'input.json')
    allrows = {}
    counts = {}
    for stage, charts in [('corpus', manifest['charts']), ('matrix', manifest['matrix'])]:
        ledgers = {x['md5']: x for x in load(p / f'{stage}-cache-ledger.json')}
        rows = []
        for c in charts:
            md = c['md5']
            f = p / 'cache' / BINARY / stage / (md + '.jsonl')
            meta = load(f.with_name(md + '.meta.json'))
            assert sha(f) == ledgers[md]['cache_sha256'] == meta['output_sha256']
            assert sha(c['path']) == c['sha256'] == meta['original_sha256']
            assert meta['binary_sha256'] == BINARY
            x = [json.loads(s) for s in f.read_text().splitlines()]
            assert len(x) == ledgers[md]['conditions'] == meta['conditions']
            for row in x:
                assert row['md5'] == md
                row['tables'] = c['tables']
            rows.extend(x)
        allrows[stage] = rows
        counts[stage] = len(rows)
    p2 = private / 'jackcalibration-20261205/recovery-regression-native'
    inputs = load(p2 / 'input.json')
    assert inputs['native_binary_sha256'] == BINARY
    public_history = Path(__file__).resolve().parents[2] / 'jackcalibration/results/recovery-historical-regression.json'
    assert sha(public_history) == '80a543105a55973499651b6e13f21179e78be3aca7a9dc6e91a60bd4f4667302'
    published = load(public_history)
    assert sha(p2 / 'input.json') == published['input_routing_sha256']
    assert sha(p2 / 'summary.json') == published['computed_summary_sha256']
    expected_fields = {'md5', 'order', 'rate', 'heads', 'total', 'judge_rank', 's', 'candidate',
        'jack_unrounded', 'candidate_jack_unrounded', 'gauge_unrounded_s', 'gauge_unrounded_candidate',
        'lamps_s', 'lamps_candidate', 'other_axis_max_abs_diff', 'gauge_action_max_abs_diff',
        'scope', 'hands_fourth', 'fits_performed'}
    def finite_tree(x):
        if isinstance(x, dict): return all(finite_tree(v) for v in x.values())
        if isinstance(x, list): return all(finite_tree(v) for v in x)
        return math.isfinite(x) if isinstance(x, (int, float)) else True
    previous_binary = published['prior_native_s_comparison']['previous_binary_sha256']
    previous_rows = private / 'jackcalibration-20261205/regression-native/rows' / previous_binary
    prior = []
    for c in inputs['charts']:
        assert sha(c['path']) == c['sha256']
        r = load(p2 / 'rows' / BINARY / (c['md5'] + '.json'))
        assert r['md5'] == c['md5']
        assert set(r) == expected_fields and finite_tree(r)
        assert r['order'] == '1234567' and r['rate'] == 1 and r['fits_performed'] == 0
        old = load(previous_rows / (c['md5'] + '.json'))
        for field in published['prior_native_s_comparison']['compared_fields']:
            assert r[field] == old[field], (c['md5'], field)
        prior.append(r)
    assert len({r['md5'] for r in prior}) == len(prior)
    by_id = {r['md5']: r for r in allrows['corpus']}
    overlap = 0
    for r in prior:
        if r['md5'] in by_id:
            overlap += 1
            for k, v in r.items():
                assert by_id[r['md5']][k] == v, (r['md5'], k)
        else:
            by_id[r['md5']] = r
    assert counts == {'corpus': 890, 'matrix': 522}
    assert len(prior) == 144 and overlap == 27 and len(by_id) == 1007
    allrows['unique'] = list(by_id.values())
    allrows['historical'] = prior
    provenance = {'binary_sha256': BINARY, 'corpus_originals': 890, 'historical_originals': 144,
                  'overlap': overlap, 'unique_originals': len(by_id), 'matrix_originals': 29,
                  'matrix_conditions': 522, 'input_sha256': sha(p / 'input.json'),
                  'corpus_ledger_sha256': sha(p / 'corpus-cache-ledger.json'),
                  'matrix_ledger_sha256': sha(p / 'matrix-cache-ledger.json'),
                  'historical_input_sha256': sha(p2 / 'input.json'),
                  'historical_committed_summary_and_input_hashes_verified': True,
                  'historical_prior_native_S_baseline_fields_exact': True,
                  'historical_original_per_row_output_hash_ledger_available': False,
                  'regression_row_sha256_digest': hashlib.sha256(json.dumps(sorted(
                      sha(f) for f in (p2 / 'rows' / BINARY).glob('*.json'))).encode()).hexdigest()}
    return allrows, provenance


def original_report(rows):
    for r in rows:
        assert all(math.isfinite(channel(r, c)) for c in AXES + ['JACK_raw', 'EASY_raw', 'HARD_raw'])
    gap = [channel(r, 'HARD_raw') - channel(r, 'EASY_raw') for r in rows]
    result = {'originals': len(rows), 'HARD_minus_EASY_raw': dist(gap),
        'EASY_above_HARD_raw': sum(x < -EPS for x in gap),
        'EASY_above_HARD_display': sum(channel(r, 'EASY') > channel(r, 'HARD') for r in rows),
        'easy_minus_one_sentinels': sum(channel(r, 'EASY') == -1 for r in rows),
        'negative_raw_easy': sum(channel(r, 'EASY_raw') < 0 for r in rows),
        'negative_raw_hard': sum(channel(r, 'HARD_raw') < 0 for r in rows),
        'channels': {c: dist([channel(r, c) for r in rows]) for c in AXES + ['EASY', 'HARD', 'radar_max']},
        'spearman_model_outputs_not_accuracy': {}, 'grouped_by_predicted_difficulty_not_truth': {}}
    for target in ['EASY_raw', 'HARD_raw']:
        result['spearman_model_outputs_not_accuracy'][target] = {
            c: corr([channel(r, c) for r in rows], [channel(r, target) for r in rows])
            for c in AXES + ['radar_max']}
        groups = defaultdict(list)
        for r in rows: groups[band(channel(r, target))].append(r)
        result['grouped_by_predicted_difficulty_not_truth'][target] = {
            b: {'originals': len(rs), 'radar_max': dist([channel(r, 'radar_max') for r in rs]),
                'axes': {c: dist([channel(r, c) for r in rs]) for c in AXES}}
            for b, rs in sorted(groups.items())}
    return result


def matrix_report(rows):
    grouped = defaultdict(list)
    for r in rows: grouped[(r['md5'], r['order'])].append(r)
    channels = AXES + ['EASY', 'HARD', 'JACK_raw', 'EASY_raw', 'HARD_raw']
    pairs = []
    for (md, order), rs in grouped.items():
        rs.sort(key=lambda r: r['rate'])
        assert [r['rate'] for r in rs] == [.98, 1, 1.02]
        for lo, hi in zip(rs, rs[1:]):
            delta = {c: channel(hi, c) - channel(lo, c) for c in channels}
            pairs.append(dict(md5=md, order=order, low=lo['rate'], high=hi['rate'],
                              baseline_hard=channel(lo, 'HARD_raw'), delta=delta))
    assert len(pairs) == 348
    summary = {}
    for c in channels:
        ds = [p['delta'][c] for p in pairs]
        threshold = EPS if c.endswith('_raw') else .0000001
        bad = [p for p in pairs if p['delta'][c] < -threshold]
        summary[c] = {'pairs': len(pairs), 'decreases': len(bad),
            'originals_with_decrease': len({p['md5'] for p in bad}),
            'exact_or_numerical_flat': sum(abs(d) <= threshold for d in ds),
            'change': dist(ds), 'worst_drop': max([-p['delta'][c] for p in bad], default=0.)}
    layouts = defaultdict(list)
    for r in rows:
        if r['rate'] == 1: layouts[r['md5']].append(r)
    spreads = {c: dist([max(channel(r, c) for r in rs) - min(channel(r, c) for r in rs)
                       for rs in layouts.values()]) for c in AXES + ['EASY_raw', 'HARD_raw']}
    return {'originals': len(layouts), 'conditions': len(rows), 'adjacent_pairs': len(pairs),
            'speed': summary, 'six_layout_spreads_at_rate_one': spreads,
            'speed_decreases_by_predicted_hard_band_not_truth': {
                b: {'pairs': len(ps), 'originals': len({p['md5'] for p in ps}),
                    'decreases': {c: sum(p['delta'][c] < -EPS for p in ps) for c in channels}}
                for b, ps in [(b, [p for p in pairs if band(p['baseline_hard']) == b])
                              for b in sorted({band(p['baseline_hard']) for p in pairs})]}}, pairs


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private_root', type=Path); ap.add_argument('public_output', type=Path)
    ap.add_argument('private_output', type=Path)
    args = ap.parse_args()
    rows, provenance = archive(args.private_root)
    matrix, pairs = matrix_report(rows['matrix'])
    result = {'schema': 'native-coherence-audit-1', 'actual_fits': 0, 'new_native_runs': 0,
        'provenance': provenance, 'numeric_tolerance': EPS,
        'corpus': original_report(rows['corpus']), 'unique': original_report(rows['unique']),
        'matrix': matrix, 'limitations': [
            'Cached outputs are fixed native predictions, not independent human difficulty targets.',
            'Only JACK and EASY/HARD were archived unrounded; other radar speed audits use displayed precision.',
            'EASY/HARD order is diagnostic only; no constraint or score sorting is introduced.',
            'A predicted level band is not validation coverage at that real human level.',
            'The corpus was predominantly selected for NOTES/DELAY research; it is not a population sample.',
            'The two device hand observations and 18 layout/rate conditions per chart are repeated computations.']}
    write(args.private_output / 'unique-originals.json', rows['unique'])
    write(args.private_output / 'speed-pairs.json', pairs)
    write(args.public_output / 'audit.json', result)
    print(json.dumps({'originals': provenance['unique_originals'], 'speed': matrix['speed'],
                      'easy_above_hard': result['unique']['EASY_above_HARD_raw']}, indent=2))


if __name__ == '__main__': main()
