"""Aggregate simultaneous-order and physical-layout controls without IDs."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def transform(raw, mode, gauge):
    values = np.asarray(raw).reshape(2, 6, 2, 2, 3)[mode, :, :, gauge, :]
    output = []
    for device in range(2):
        v = values[:, device, :]
        output.extend([v[:, 0].mean(), np.mean(v[:, 1] ** 4) ** .25,
                       np.mean(v[:, 2] ** 2) ** .5, v[:, 0].std()])
    return np.log1p(output)


def one(root):
    source = json.loads((root / 'input.json').read_text())
    order = rows(root / 'simultaneous.jsonl')
    original = rows(root / 'originals.jsonl')
    report = {'input_sha256': sha(root / 'input.json'),
              'outputs_sha256': {name: sha(root / name) for name in ('simultaneous.jsonl', 'originals.jsonl')},
              'binary_sha256': source['binary_sha256'],
              'absorbing_header_sha256': source['inputs_sha256']['repository/v53/gaugefit/history/absorbing.hpp'],
              'paths_per_condition': source['paths_per_condition'], 'grid_ratio': source['grid_ratio'],
              'order_originals': len(order), 'physical_layout_originals': len(original),
              'physical_layout_device_conditions': sum(row['layout_device_conditions'] for row in original),
              'physical_hand_rows_bit_exact': sum(row['hand_rows_exact'] for row in original),
              'canonical_vs_reversed_path_pairs': sum(2 * row['paths_per_mode_gauge'] for row in order),
              'observed_hard_reentries': sum(row['observed_hard_reentries'] for row in order),
              'comparison': []}
    for mode in range(2):
        for gauge in range(2):
            data = [next(c for c in row['comparisons'] if c['mode'] == mode and c['gauge'] == gauge) for row in order]
            delta = np.asarray([transform(row['raw_reversed'], mode, gauge) -
                                transform(row['raw_original'], mode, gauge) for row in order])
            report['comparison'].append({
                'mode': ('independent', 'clustered')[mode], 'gauge': ('EASY', 'HARD')[gauge],
                'path_pairs': sum(row['paths_per_mode_gauge'] for row in order),
                'changed': sum(v['changed'] for v in data), 'raised_by_reversal': sum(v['raised'] for v in data),
                'maximum_absolute_required_load_change': max(v['max_absolute_change'] for v in data),
                'mean_signed_required_load_change': sum(v['sum_signed_change'] for v in data) /
                    sum(row['paths_per_mode_gauge'] for row in order),
                'changed_chart_features': int(np.any(np.abs(delta) > 1e-10, axis=1).sum()),
                'maximum_absolute_log_feature_change': np.max(np.abs(delta), axis=0).tolist(),
                'mean_absolute_log_feature_change': np.mean(np.abs(delta), axis=0).tolist()})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('current', type=Path)
    parser.add_argument('--pilot', type=Path)
    parser.add_argument('--reference-raw', type=Path)
    parser.add_argument('--output', type=Path, default=HERE / 'order-controls.json')
    args = parser.parse_args()
    result = {'schema': 'gaugefit-absorption-order-controls-1',
              'source_sha256': sha(__file__), 'new_model_fits': 0, 'outside_targets_read': False,
              'reversal': 'Reverse each simultaneous row after assigning its original per-head threshold; all demands and shocks are preserved.',
              'current': one(args.current)}
    if args.pilot:
        result['superseded_pilot'] = one(args.pilot)
    if args.reference_raw:
        reference = {}
        for line in args.reference_raw.read_text().splitlines():
            fields = line.split()
            assert fields[0] not in reference
            reference[fields[0]] = np.asarray(fields[1:], float)
        current = rows(args.current / 'simultaneous.jsonl')
        for row in current:
            assert np.array_equal(np.asarray(row['raw_original']), reference[row['chart']])
        result['current']['canonical_extractor_equality'] = {
            'charts': len(current), 'raw_values_per_chart': 144, 'bit_exact': True,
            'reference_sha256': sha(args.reference_raw)}
        fresh = rows(args.current / 'originals.jsonl')
        matched = [row for row in fresh if row['chart'] in reference]
        for row in matched:
            assert np.array_equal(np.asarray(row['raw']), reference[row['chart']])
        result['current']['fresh_BMS_vs_archived_clock_equality'] = {
            'fresh_originals': len(fresh), 'matched': len(matched),
            'raw_values_per_chart': 144, 'bit_exact_matched': len(matched)}
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result['current']['comparison'], indent=2))


if __name__ == '__main__':
    main()
