"""Check neutral-coordinate invariance using full native TOTAL remeasurement.

Only four preselected originals are used. This is a source-consistency check,
not a label evaluation or an additional fit. Raw outputs remain private.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('initial_input', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(REPO):
        raise ValueError('private outputs must remain outside Git')
    binary_sha = sha(args.binary)
    assert binary_sha == load(HERE / 'build.json')['binary_sha256']
    charts = load(args.initial_input)['charts']
    initial = {r['chart']: r for r in (json.loads(line) for line in
        args.initial_input.with_name('initial.jsonl').read_text().splitlines())}
    common = {6, 49, 50, 51, 79, 80, 95, 96, 97, 111, 112, 113, 127,
              128, 129, 239, 240, 241, 300, 500, 1000, 5000, 10000}
    jobs = []
    for chart in charts:
        normal = int(initial[chart['md5']]['normal_total'])
        totals = sorted(common | {normal - 1, normal, normal + 1})
        jobs.append({'chart': chart, 'totals': totals})
    write(args.output / 'input.json', {
        'source_input_sha256': sha(args.initial_input), 'binary_sha256': binary_sha,
        'selection': 'same four originals as the initial source identity check',
        'jobs': jobs})
    start = time.monotonic()

    def run(job):
        chart = job['chart']
        assert sha(chart['path']) == chart['sha256']
        out = args.output / 'cache' / binary_sha / (chart['md5'] + '.jsonl')
        meta = out.with_suffix('.meta.json')
        reused = False
        if out.exists() and meta.exists():
            existing = load(meta)
            assert existing['binary_sha256'] == binary_sha
            assert existing['original_sha256'] == chart['sha256']
            assert existing['totals'] == job['totals'] and existing['output_sha256'] == sha(out)
            reused = True
        else:
            result = subprocess.run([str(args.binary), '--totals',
                ','.join(map(str, job['totals'])), chart['path']],
                capture_output=True, text=True, check=True)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(result.stdout)
            write(meta, {'binary_sha256': binary_sha, 'original_sha256': chart['sha256'],
                'totals': job['totals'], 'output_sha256': sha(out)})
        rows = [json.loads(line) for line in out.read_text().splitlines()]
        assert len(rows) == len(job['totals'])
        fixed_fields = ['neutral_actions',
            'easy_coordinates', 'hard_coordinates', 'easy_base_coordinates',
            'hard_base_coordinates', 'hands', 'sequence']
        for row in rows:
            assert row['valid']
            for field in fixed_fields:
                assert row[field] == rows[0][field], (chart['md5'], field, row['total'])
            if row['total'] < 50:
                assert row['lamps'][0] == -1
        same_poor = 0
        for first, second in zip(rows, rows[1:]):
            ge, gh = first['gauge_unrounded']
            ne, nh = second['gauge_unrounded']
            if first['total'] >= 50:
                assert ne <= ge + 1e-10, (chart['md5'], 'easy_direction', first['total'], second['total'])
            assert nh <= gh + 1e-10, (chart['md5'], 'hard_direction', first['total'], second['total'])
            if first['gauge_path']['g47_hard_poor_loss'] == second['gauge_path']['g47_hard_poor_loss']:
                assert first['hard_cost'] == second['hard_cost'] and gh == nh
                same_poor += 1
        return {'chart': chart['md5'], 'reused': reused, 'conditions': len(rows),
                'adjacent_pairs': len(rows) - 1, 'equal_poor_pairs': same_poor,
                'actual_risk_radar_varies_with_total': any(row['radar'] != rows[0]['radar'] for row in rows),
                'output_sha256': sha(out)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        ledger = list(pool.map(run, jobs))
    write(args.output / 'ledger.json', ledger)
    result = {
        'schema': 'gaugefit-total-invariance-1', 'originals': len(ledger),
        'conditions': sum(r['conditions'] for r in ledger),
        'adjacent_total_pairs': sum(r['adjacent_pairs'] for r in ledger),
        'equal_poor_hard_exact_pairs': sum(r['equal_poor_pairs'] for r in ledger),
        'coordinates_163_exactly_invariant': True,
        'neutral_actions_hands_sequence_exactly_invariant': True,
        'actual_risk_radar_total_sensitive_originals': sum(r['actual_risk_radar_varies_with_total'] for r in ledger),
        'easy_nonincreasing_for_total_at_least_50': True,
        'hard_nonincreasing_and_equal_at_equal_poor_damage': True,
        'invalid_easy_below_total_50_preserved': True,
        'native_processes_executed': sum(not r['reused'] for r in ledger),
        'native_conditions_executed': sum(r['conditions'] for r in ledger if not r['reused']),
        'cached_processes_reused': sum(r['reused'] for r in ledger),
        'native_processes_in_observation_cache': len(ledger),
        'native_conditions_in_observation_cache': sum(r['conditions'] for r in ledger),
        'binary_sha256': binary_sha, 'input_sha256': sha(args.output / 'input.json'),
        'ledger_sha256': sha(args.output / 'ledger.json'),
        'new_model_fits': 0, 'new_label_evaluations': 0,
        'prior_check_failure': 'Initial check incorrectly required actual-risk radar to be TOTAL invariant; neutral gauge coordinates are invariant but radar retains actual Risk. The identical cached observations are rechecked with that invalid assertion removed.',
        'elapsed_seconds': time.monotonic() - start}
    write(HERE / 'controls.json', result)
    print(json.dumps(result, indent=2), flush=True)


if __name__ == '__main__':
    main()
