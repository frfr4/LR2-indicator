"""Independently check PSD, S recovery at zero weight, and R isolation.

The only fits are first-original-fold EASY/HARD S reproduction and the same
two lamps with the additive coefficient set to zero: four completed fits.
"""
import argparse
from dataclasses import asdict
import hashlib
import inspect
import json
import os
from pathlib import Path
import sys
import time

for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
import train
import additive
import search


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('extra', type=Path)
    parser.add_argument('private', type=Path)
    parser.add_argument('--output', type=Path, default=HERE / 'additive-controls.json')
    args = parser.parse_args()
    if args.private.resolve().is_relative_to(REPO):
        raise ValueError('Model audit checkpoints must remain private')
    args.private.mkdir(parents=True, exist_ok=True)
    source = {str(path.relative_to(REPO)): sha(path) for path in
              [Path(__file__), *train.sources()]}
    identity = {'source_sha256': source, 'development_sha256': sha(args.dataset / 'development.npz'),
                'extra_sha256': sha(args.extra), 'fold': 0, 'split': 0,
                'spec': asdict(train.MODEL), 'planned_lamp_fits': 4}
    existing = args.private / 'identity.json'
    if existing.exists():
        if json.loads(existing.read_text()) != identity:
            raise ValueError('Audit identity changed; use a new destination')
        if (args.private / 'result.json').exists():
            report = json.loads((args.private / 'result.json').read_text())
            train.dump(args.output, report)
            print('Reused completed additive audit; no new fits')
            return
    train.dump(existing, identity)
    d = train.load_development(args.dataset / 'development.npz')
    group = train.folds(d, 0)
    _, aux = train.auxiliary(args.dataset, 0, 0, d, group)
    extra = train.additional(args.extra, d)
    base = train.designs(d, None, 0.)
    augmented = train.designs(d, extra, 1., 'additive')
    original_kernel = search.kernel
    original_learn_kernel = search.learn.__globals__['kernel']
    original_infer_kernel = search.infer.__globals__['kernel']

    # The R model has only 73 coordinates and never calls the additive kernel.
    # Inspect its numerical Gram before and after private operation adaptation.
    r_inputs = [train.design(d, gauge, train.Spec('none'))[0][group != 0][:64] for gauge in (0, 1)]
    r_before = [search.kernel(x, x, .09, .75) for x in r_inputs]
    learn0, infer0 = additive.operations(0.)
    learn1, infer1 = additive.operations(.85)
    assert learn0.__globals__ is not search.learn.__globals__
    assert infer0.__globals__ is not search.infer.__globals__
    assert learn1.__globals__ is not learn0.__globals__
    assert search.kernel is original_kernel
    assert search.learn.__globals__['kernel'] is original_learn_kernel
    assert search.infer.__globals__['kernel'] is original_infer_kernel
    assert all(np.array_equal(first, search.kernel(x, x, .09, .75)) for first, x in zip(r_before, r_inputs))
    assert inspect.signature(train.fit_fold).parameters['kernel_mode'].default == 'concat'

    rng = np.random.default_rng(531205)
    kernel_checks = []
    for magnitude in (1e-4, 1., 20.):
        x = rng.normal(size=(96, 167))
        x[:, 163:] *= magnitude
        # Include duplicate and zero new coordinates to exercise null modes.
        x[0, 163:] = 0.
        x[1] = x[2]
        y = x[:, 163:]
        sq = np.sum((y[:, None, :] - y[None, :, :]) ** 2, axis=2)
        norm = np.sum(y ** 2, axis=1)
        centered = (np.exp(-.13 * sq) - np.exp(-.13 * norm)[:, None]
                    - np.exp(-.13 * norm)[None, :] + 1. + .75 * (y @ y.T))
        for strength in (0., .25, .85):
            matrix = additive.kernel(x, x, .13, .75, strength)
            expected = search.kernel(x[:, :163], x[:, :163], .13, .75) + strength ** 2 * centered
            assert np.allclose(matrix, expected, rtol=1e-13, atol=1e-13)
            if strength == 0.:
                assert np.array_equal(matrix, expected)
            eigen = np.linalg.eigvalsh(matrix)
            tolerance = 1e-11 * max(1., float(np.max(np.abs(eigen))))
            assert eigen[0] >= -tolerance
            kernel_checks.append({'extra_magnitude': magnitude, 'strength': strength,
                                  'smallest_eigenvalue': float(eigen[0]), 'psd_tolerance': tolerance,
                                  'symmetric_max_abs': float(np.max(np.abs(matrix - matrix.T)))})
        eigen = np.linalg.eigvalsh(centered)
        assert eigen[0] >= -1e-11 * max(1., float(np.max(np.abs(eigen))))

    events_path = args.private / 'fit-events.json'
    events = json.loads(events_path.read_text()) if events_path.exists() else []
    results, models = {}, {}
    for name, design, mode in [('S', base, 'concat'), ('zero_additive', augmented, 'additive')]:
        checkpoint = args.private / (name + '.npz')
        if checkpoint.exists():
            with np.load(checkpoint, allow_pickle=False) as f:
                results[name] = [f['easy_raw'], f['hard_raw']]
                models[name] = [tuple(f[f'{j}_{key}'] for key in ('mean', 'scale', 'center', 'alpha', 'cost')) for j in (0, 1)]
            continue
        def record(gauge):
            events.append({'role': name, 'gauge': gauge, 'fold': 0, 'completed_ns': time.time_ns(), 'lamp_fits': 1})
            train.dump(events_path, events)
        mask, raw, fitted = train.fit_fold(d, design, aux, group, 0, train.MODEL, record, mode, 0.)
        arrays = {'mask': mask, 'easy_raw': raw[0], 'hard_raw': raw[1]}
        for j, model in enumerate(fitted):
            for key, value in zip(('mean', 'scale', 'center', 'alpha', 'cost'), model):
                arrays[f'{j}_{key}'] = value
        train.save_npz(checkpoint, **arrays)
        results[name], models[name] = raw, fitted
    assert len(events) == 4
    equivalence = []
    for gauge in (0, 1):
        first, second = models['S'][gauge], models['zero_additive'][gauge]
        # Input vectors contain four extra columns, but all S columns, loss
        # coefficients, actual costs and predictions must be unchanged.
        checks = [np.array_equal(first[0], second[0][:163]),
                  np.array_equal(first[1], second[1][:163]),
                  np.array_equal(first[2], second[2][:, :163]),
                  np.array_equal(first[3], second[3]), np.array_equal(first[4], second[4]),
                  np.array_equal(results['S'][gauge], results['zero_additive'][gauge])]
        equivalence.append({'gauge': ('EASY', 'HARD')[gauge], 'all_exact': all(checks),
                            'parts_exact': checks,
                            'max_raw_difference': float(np.max(np.abs(results['S'][gauge] - results['zero_additive'][gauge])))})
    assert all(row['all_exact'] for row in equivalence)
    first = train.predict(results['S'], d['m'], *train.BLEND)
    second = train.predict(results['zero_additive'], d['m'], *train.BLEND)
    assert np.array_equal(first, second)
    assert search.kernel is original_kernel and search.learn.__globals__['kernel'] is original_learn_kernel
    assert all(np.array_equal(first, search.kernel(x, x, .09, .75)) for first, x in zip(r_before, r_inputs))
    report = {'schema': 'gaugefit-additive-kernel-controls-1', 'identity_sha256': sha(existing),
              'source_sha256': source, 'kernel_checks': kernel_checks, 'zero_weight_equivalence': equivalence,
              'completed_control_lamp_fits': len(events), 'completed_control_model_specs': 2,
              'source_family_folds': 1, 'outside_targets_opened': False,
              'new_R_lamp_fits': 0, 'R_gram_before_after_bit_exact': True,
              'R_default_kernel_is_original': True, 'search_globals_unchanged': True,
              'S_and_zero_additive_predictions_bit_exact': True,
              'fit_events_sha256': sha(events_path)}
    train.dump(args.private / 'result.json', report)
    train.dump(args.output, report)
    print(json.dumps({'completed_control_lamp_fits': len(events), 'equivalence': equivalence,
                      'R_kernel_isolated': True, 'outside_targets_opened': False}, indent=2))


if __name__ == '__main__':
    main()
