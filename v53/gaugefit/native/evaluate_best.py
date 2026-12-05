"""Evaluate one frozen candidate on the historical outside BEST records.

This runner reuses the reconstructed S player abilities and slopes. It never
fits player strengths, chart proxy targets, or new calibration parameters.
The caller must complete candidate selection and provide a frozen prediction
hash before any outside inputs are opened. All generated files stay private.
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'

import numpy as np
from scipy.special import expit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
V53 = REPO / 'v53'
sys.path.insert(0, str(V53 / 'rounds'))
import common
from evaluate_t import players as historical_players
from players_fit import joined
from training import latent, stars


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_tsv(path):
    with Path(path).open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def json_write(path, value):
    data = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + '\n'
    common.atomic(path, data.encode())


def display(value):
    return np.copysign(np.floor(np.abs(value) * 100. + .5), value) / 100.


def candidate_rows(path, ids):
    with path.open() as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        fields = tuple(reader.fieldnames or ())
        if fields not in (('md5', 'candidate_easy', 'candidate_hard'), ('md5', 'EASY', 'HARD')):
            raise ValueError('Predictions require md5, candidate_easy, candidate_hard columns')
        values = {}
        for row in reader:
            if None in row or row['md5'] in values:
                raise ValueError('Duplicate identity or malformed prediction row')
            values[row['md5']] = [float(row[key]) for key in fields[1:]]
    if set(ids) != values.keys():
        raise ValueError('Prediction identities differ from the restored clock cohort')
    result = np.asarray([values[key] for key in ids])
    if not np.isfinite(result).all():
        raise ValueError('Nonfinite frozen prediction')
    return display(result)


def aggregate(users, charts, labels, eta, mask):
    uu, ii, yy = users[mask], charts[mask], labels[mask]
    zz = eta[mask]
    if not len(ii):
        return {'players': 0, 'charts': 0, 'records': 0}
    error = (expit(zz) - yy) ** 2
    loss = np.logaddexp(0., (1. - 2. * yy) * zz)
    count = np.bincount(ii)
    used = count > 0
    chart_error = np.bincount(ii, weights=error)[used] / count[used]
    chart_loss = np.bincount(ii, weights=loss)[used] / count[used]
    return {'players': int(len(np.unique(uu))), 'charts': int(used.sum()),
            'records': int(len(ii)), 'observed': float(yy.mean()),
            'brier': float(error.mean()), 'chart_brier': float(chart_error.mean()),
            'logloss': float(loss.mean()), 'chart_logloss': float(chart_loss.mean())}


def scores(d, baseline, candidate, spread):
    u, i, best = joined(d)
    high = spread >= np.quantile(spread[d['dev']], .75)
    historical = {(row['lamp'], row['group']): row for row in
        read_tsv(V53 / 'fingering/results/players.tsv')}
    unrated = {row['lamp']: row for row in read_tsv(V53 / 'rounds/results/unrated.tsv')}
    results = []
    for gauge, lamp in enumerate(('easy', 'hard')):
        with np.load('s_skill_' + lamp + '.npz', allow_pickle=False) as skill:
            strength, count, slope, difficulty = (skill[key] for key in ('x', 'count', 'a', 'b'))
        with np.load('s_aux_-1.npz', allow_pickle=False) as auxiliary:
            aux = auxiliary[lamp]
            common_slope = float(np.median(aux[np.isfinite(aux[:, 0]), 3]))
        latent_targets = [latent(values[:, gauge], d['m']) for values in (baseline, candidate)]
        for rated in (True, False):
            take = (~d['dev'][i] & (np.isfinite(d['Y'][i, gauge]) == rated) & (count[u] >= 8))
            uu, ii = u[take], i[take]
            yy = (best[take] >= 2 + 2 * gauge).astype(float)
            aa = slope[ii] if rated else common_slope
            xx = strength[uu]
            logits = {'S': aa * (xx - latent_targets[0][ii]),
                      'candidate': aa * (xx - latent_targets[1][ii])}
            groups = [('all', np.ones(len(ii), bool))]
            if rated:
                logits['reference'] = aa * (xx - difficulty[ii])
                near = np.abs(stars(xx, d['m']) - d['Y'][ii, gauge]) <= 1.
                groups += [('near', near), ('high_spread', high[ii]),
                           ('lower_spread', ~high[ii]), ('near_high', near & high[ii]),
                           ('near_lower', near & ~high[ii])]
            for group, mask in groups:
                models = {name: aggregate(uu, ii, yy, eta, mask) for name, eta in logits.items()}
                base = models['S']
                old = historical[lamp, group] if rated else unrated[lamp]
                if (base['records'] != int(old['records']) or
                        round(base['brier'], 7) != float(old['S_brier']) or
                        round(base['chart_brier'], 7) != float(old['S_chart_mean' if rated else 'S_chart_brier'])):
                    raise ValueError('Historical S BEST denominator or Brier reproduction differs: ' + lamp + '/' + group)
                results.append({'lamp': lamp, 'public_reference': rated, 'group': group,
                                'slope': 'published_per_chart' if rated else common_slope,
                                'models': models})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared', type=Path)
    parser.add_argument('predictions', type=Path)
    parser.add_argument('freeze', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prepared, predictions, freeze, output = (p.resolve() for p in
        (args.prepared, args.predictions, args.freeze, args.output))
    if output.is_relative_to(REPO):
        raise ValueError('BEST evaluation outputs must remain outside the repository')
    frozen = json.loads(freeze.read_text())
    if frozen.get('selection_complete') is not True or frozen.get('predictions_sha256') != digest(predictions):
        raise ValueError('A completed selection and matching frozen predictions are required')
    output.mkdir(parents=True, exist_ok=True)
    os.umask(0o077)
    with (output / '.evaluation.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        paths = [Path(__file__), V53 / 'rounds/evaluate_t.py', V53 / 'rounds/common.py',
                 V53 / 'fingering/players_fit.py', V53 / 'fingering/training.py',
                 V53 / 'balance/fit_r.py', V53 / 'fingering/results/players.tsv',
                 V53 / 'rounds/results/unrated.tsv', V53 / 'fingering/results/charts-v53s.tsv.gz']
        identity = {'freeze_sha256': digest(freeze), 'predictions_sha256': digest(predictions),
                    'code_and_reference_sha256': {str(p.relative_to(REPO)): digest(p) for p in paths},
                    'private_inputs_sha256': {name: digest(prepared / name) for name in
                        ('s_inputs.npz', 'observations.zip', 's_skill_easy.npz', 's_skill_hard.npz', 's_aux_-1.npz')}}
        if (output / 'identity.json').exists():
            if json.loads((output / 'identity.json').read_text()) != identity:
                raise ValueError('This evaluation directory is already bound to different frozen inputs')
            if (output / 'result.json').exists():
                print(json.dumps({'reused_frozen_evaluation': True, 'result_sha256': digest(output / 'result.json')}))
                return
        else:
            json_write(output / 'identity.json', identity)
        os.chdir(prepared)
        d = common.load()
        assert d['dev'].sum() == 2027 and (~d['dev']).sum() == 808
        assert not set(d['family'][d['dev']]) & set(d['family'][~d['dev']])
        catalog = common.read_table(V53 / 'fingering/results/charts-v53s.tsv.gz')[d['T']]
        assert np.array_equal(catalog[:, 0], d['md'])
        baseline = catalog[:, 13:11:-1].astype(float)
        candidate = candidate_rows(predictions, d['md'])
        hand = d['hand'][:, :, :, 1, 8]
        spread = (np.ptp(hand, axis=1) / hand.mean(1)).mean(1)
        common.OUT = output
        # This unmodified routine verifies the original S Brier groups and
        # computes common-player pair order. It performs no fit.
        historical_players(d, baseline, candidate, spread, 'candidate', common.save)
        result = {'schema': 'gaugefit-frozen-best-evaluation-1',
                  'historical_outside_reused': True, 'new_untouched_cohort': False,
                  'new_model_fits': 0, 'new_player_ability_fits': 0, 'new_chart_proxy_fits': 0,
                  'postfreeze_candidate_evaluations': 1, 'auc_added': False,
                  'same_player_chart_records_for_all_models': True,
                  'groups': scores(d, baseline, candidate, spread),
                  'pairs': read_tsv(output / 'pairs.tsv'),
                  'identity_sha256': digest(output / 'identity.json')}
        json_write(output / 'result.json', result)
        print(json.dumps({'historical_S_reproduced': True, 'new_model_fits': 0,
                          'groups': len(result['groups']), 'result_sha256': digest(output / 'result.json')}, indent=2))


if __name__ == '__main__':
    main()
