"""Check saved training centres against development-only family partitions.

No fit, outside input, or BEST observation is read. Saved means/scales and every
kernel centre must come exclusively from the declared training rows.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    with np.load(path, allow_pickle=False) as archive:
        return {key: archive[key] for key in archive.files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('fits', type=Path)
    parser.add_argument('results', type=Path, nargs='+')
    parser.add_argument('--extra', type=Path)
    parser.add_argument('--output', type=Path, default=HERE / 'training-review.json')
    args = parser.parse_args()
    development = args.dataset / 'development.npz'
    d = load(development)
    assert len(d['md']) == 2027 and d['dev'].all()
    assert len(set(d['family'])) == 1396
    assert len(set(d['md'])) == len(d['md'])
    checked = []
    for path in args.results:
        result = json.loads(path.read_text())
        assert result['data_sha256'] == sha(development)
        repeat = result['repeat']
        fold = d['fold'] if repeat == 0 else np.asarray([
            int(hashlib.sha256(('T1/' + str(f)).encode()).hexdigest()[:8], 16) % 5 for f in d['family']])
        z = [d['X'][j] for j in (0, 1)]
        weights = [d['S_input_weight'][j] for j in (0, 1)]
        if result['extra_sha256'] is not None:
            assert args.extra is not None and sha(args.extra) == result['extra_sha256']
            data = load(args.extra)
            assert len(set(data['md'])) == len(data['md'])
            pos = {key: i for i, key in enumerate(data['md'])}
            order = [pos[key] for key in d['md']]
            for j, name in enumerate(('easy', 'hard')):
                extra = data[name][order]
                z[j] = np.column_stack((z[j], extra))
                factor = 1. if result.get('kernel_mode') == 'additive' else result['strength']
                weights[j] = np.r_[weights[j], np.full(extra.shape[1], factor / np.sqrt(extra.shape[1]))]
        root = args.fits / result['digest']
        centres, fold_hashes = [0, 0], {}
        for k in range(5):
            tr = fold != k
            assert not set(d['family'][tr]) & set(d['family'][~tr])
            checkpoint = root / f'fold_{k}.npz'
            saved = load(checkpoint)
            assert np.array_equal(saved['mask'], ~tr)
            auxiliary = args.dataset / (f'aux_{k}.npz' if repeat == 0 else f'aux_T1_{k}.npz')
            assert str(saved['auxiliary_sha256']) == sha(auxiliary)
            aux = load(auxiliary)
            assert np.array_equal(aux['md'], d['md'])
            for j, name in enumerate(('easy', 'hard')):
                assert not np.isfinite(aux[name][~tr, 0]).any()
                use = tr & np.isfinite(d['Y'][:, j])
                extra = tr & ~np.isfinite(d['Y'][:, j]) & np.isfinite(aux[name][:, 0]) & (result['spec']['aux'] > 0.)
                joint = use | extra
                mean, std = z[j][use].mean(0), z[j][use].std(0)
                scale = weights[j] / np.where(std > 1e-8, std, 1.)
                expected = (z[j][joint] - mean) * scale
                for field, value in [('mean', mean), ('scale', scale), ('center', expected)]:
                    assert np.array_equal(saved[f'{j}_{field}'], value), (result['model'], repeat, k, j, field)
                assert np.isfinite(saved[f'{j}_alpha']).all() and (saved[f'{j}_cost'] >= 0.).all()
                if j == 0:
                    paired = use[joint] & np.isfinite(d['Y'][joint, 1])
                    assert (saved[f'{j}_alpha'][~paired, 2] == 0.).all()
                centres[j] += int(joint.sum())
            fold_hashes[str(k)] = sha(checkpoint)
        checked.append({'model': result['model'], 'split': repeat,
                        'result_sha256': sha(path), 'saved_fold_sha256': fold_hashes,
                        'lamp_models_checked': 10, 'centres_checked_by_lamp': centres,
                        'training_means_scales_centres_exact': True,
                        'recovery_advantage_supervised_only_by_training_paired_anchors': True})
    report = {'schema': 'gaugefit-training-centres-review-1', 'source_sha256': sha(__file__),
              'development_sha256': sha(development), 'new_model_fits': 0,
              'outside_data_opened': False, 'best_data_opened': False,
              'development_charts': 2027, 'development_families': 1396,
              'checks': checked}
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'models_checked': sum(x['lamp_models_checked'] for x in checked),
                      'new_model_fits': 0, 'outside_data_opened': False}))


if __name__ == '__main__':
    main()
