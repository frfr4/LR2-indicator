"""연속 두 화음의 모든 손가락이 바뀌는 동작에 대해 개발 곡군에서만 가격을 적합한다."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import random
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
from scipy.optimize import nnls

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'fingering'))
from radar_s import trainset, panels, PRIMARY, roles
from layout_controls import patterns, orders, speeds, synthetic_charts
sys.path.insert(0, str(HERE.parent / 'generalize'))
import axis_long

CLOCK_HASH = '848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7'
AXES = ['NOTES', 'TECH', 'DELAY', 'JACK', 'CHORD', 'STAMINA', 'SCRATCH', 'SOF-LAN']


def fit(work, base, target, sel, audit=None):
    # squared units become approximately points through (old + reference).
    # Repeated robust NNLS downweights poorly explained reference peaks.
    den = base[sel] + target[sel]
    a = work[sel] ** 2 / den[:, None]
    b = target[sel] - base[sel]
    weight = np.ones(len(a))
    for _ in range(6):
        used = weight
        price_squared = nnls(a * used[:, None], b * used)[0]
        weight = 1 / np.sqrt(np.hypot(1., (a @ price_squared - b) / 38.))
    if audit is not None:
        active = work[sel] > 0.
        weighted = a * used[:, None]
        # Positive derivative at a coefficient fixed to zero means increasing
        # that squared price raises this fit's weighted squared error.
        gradient = 2. * weighted.T @ (weighted @ price_squared - b*used)
        norm = np.sqrt((weighted**2).sum(axis=0))
        audit.update(
            charts=len(b), bilateral_positive_charts=int(sum(active[:, 0])),
            hand_positive_charts=int(sum(active[:, 1])),
            both_positive_charts=int(sum(active.all(1))),
            S_chord_above_reference=int(sum(b < 0.)),
            feature_correlation=float(np.corrcoef(work[sel].T)[0, 1]),
            design_rank=int(np.linalg.matrix_rank(weighted)),
            unit_column_condition=float(np.linalg.cond(weighted / norm)),
            weighted_gradient_squared_prices=gradient.tolist())
    return np.sqrt(price_squared)


def price(chord, work, rates):
    return np.hypot(chord, np.hypot(work[..., 0] * rates[0], work[..., 1] * rates[1]))


def transition_counts(selected):
    result = dict(key_transitions=0, disjoint_chord_transitions=0,
                  original_bilateral=0, original_single_hand=0)
    with Path('clocks').open() as clocks:
        for line in clocks:
            if line.split(None, 1)[0] not in selected:
                continue
            fields = line.split()
            count = int(fields[74])
            bits = list(map(int, fields[76:75+2*count:2]))
            assert len(bits) == count
            result['key_transitions'] += count - 1
            for old, now in zip(bits, bits[1:]):
                if old & now or min(old.bit_count(), now.bit_count()) < 2:
                    continue
                result['disjoint_chord_transitions'] += 1
                label = 'original_bilateral' if (now & 7 and now & 120) else 'original_single_hand'
                result[label] += 1
    return result


def stats(errors):
    return dict(n=len(errors), mae=errors.mean(), median=np.median(errors),
                p90=np.quantile(errors, .9), worst=errors.max(),
                over_100=int(np.sum(errors > 100)))


def native(exe, mode, rows):
    buf = io.StringIO()
    np.savetxt(buf, rows, fmt='%.17g')
    args = [str(exe), *map(str, mode)]
    return np.loadtxt(io.StringIO(subprocess.check_output(args, input=buf.getvalue(), text=True)))


def controls(exe, rates):
    rng = random.Random(53022)
    additional = [''.join(rng.sample('1234567', 7)) for _ in range(4)]
    layouts = [*orders, *additional]
    assert len(set(layouts)) == len(layouts)
    with tempfile.TemporaryDirectory() as tmp:
        paths = list(synthetic_charts(Path(tmp), speeds))
        output = subprocess.check_output([exe, '--charts', ' '.join(layouts), *paths], text=True)
    archived = HERE.parent / 'fingering/results/controls.tsv'
    with archived.open() as f:
        baseline = {(r['case'], r['order']): r for r in csv.DictReader(f, delimiter='\t')}
    grouped = {}
    for row in output.splitlines():
        name, order, *numbers = row.split()
        pattern, bpm = name.rsplit('_', 1)
        jack, chord, *work = map(float, numbers)
        if order in orders:
            sample = baseline[name, order]
            assert abs(round(jack, 2)-float(sample['JACK'])) < 1.e-9
            assert abs(round(chord, 2)-float(sample['CHORD'])) < 1.e-9
        for dev, features in zip(('kb', 'controller'), np.reshape(work, (2, 2))):
            grouped[pattern, order, dev, int(bpm)] = [jack, chord, price(chord, features, rates), *features]
    for pattern in patterns:
        for order in layouts:
            for dev in ('kb', 'controller'):
                rows = np.array([grouped[pattern, order, dev, bpm] for bpm in speeds])
                assert np.all(np.diff(rows, axis=0) >= -1.e-9)
                if pattern in ('jack', 'pivot', 'stagger', *orders, '7531642'):
                    assert not rows[:, 3:].any()
    examples = {}
    for pattern in ['disjoint', 'chord', 'jack', 'pivot', 'scratch', 'stagger']:
        samples = [grouped[pattern, o, d, 150] for o in orders for d in ('kb', 'controller')]
        examples[pattern] = dict(S_JACK=samples[0][0], S_CHORD=samples[0][1],
            visual_NOTES=float(baseline[pattern+'_150','1234567']['NOTES']),
            new_kb=samples[0][2], new_controller=samples[1][2],
            new_min=min(x[2] for x in samples), new_max=max(x[2] for x in samples))
    return dict(physical_order_speed_pairs=468, device_speed_pairs=936, random_layouts=additional,
                extra_physical_order_speed_pairs=312, extra_device_speed_pairs=624, examples=examples)


def main(args):
    exe = args.exe.resolve()
    assert hashlib.sha256(Path('clocks').read_bytes()).hexdigest() == CLOCK_HASH
    with Path('clocks').open('rb') as clocks, tempfile.TemporaryFile() as out:
        subprocess.run([exe, '--clocks'], stdin=clocks, stdout=out, check=True)
        out.seek(0)
        data = [l.decode().split() for l in out]
    with np.load('s_inputs.npz', allow_pickle=False) as d:
        study, ids, solo, dev, y = trainset(d)
        x, fold, family, md = (d[k] for k in ['radar', 'fold', 'family', 'md'])
        frozen = json.loads((HERE.parent / 'generalize/results/axis_final.json').read_text())
        axis_long.D, axis_long.X = {'hand': d['hand']}, x
        axis_long.work.cache_clear()
        basis = axis_long.basis(frozen['choice']['params'])
        old_candidate = np.round((basis * np.array(frozen['beta'])).sum(2), 2)
    assert list(md) == [r[0] for r in data]
    by_layout = np.array([r[1:] for r in data], float).reshape(len(md), 3, 12, 2)
    assert np.isfinite(by_layout).all() and (np.diff(by_layout, axis=1) >= 0.).all()
    typical = by_layout.mean(axis=2)
    work = typical[:, 1]
    raw_speed = HERE.parent / 'rounds/results/speed_input.tsv.gz'
    with gzip.open(raw_speed, 'rt') as src:
        speed = [l.split() for l in src]
    assert list(md) == [r[0] for r in speed]
    scaled = native(exe, ['--scale'], np.array([r[1:] for r in speed], float).reshape(-1, 2))
    scaled = scaled.reshape(len(md), 3, 2)
    np.testing.assert_allclose(scaled[:, 1], x[:, 3:5], atol=.005001, rtol=0)
    hard = study.hard[ids]
    held = ~dev & np.isfinite(hard)
    assert dev.sum() == 808 and held.sum() == 428
    shared = set(family[dev]) & set(family[held])
    strict_held = held & ~np.isin(family, list(shared))
    # The published radar reference itself was fitted before P/S, on a broader
    # development pool. See v53/research/scale_study.py::trial.
    scale_training = (study.c.split == 'development') & (study.hard >= 3) & (study.hard <= 26)
    scale_families = set(study.c.family[scale_training])
    clean_reference = strict_held & ~np.isin(family, list(scale_families))
    excluded_all_development = strict_held & (study.c.split[ids] != 'development')
    original_development_families = set(study.c.family[study.c.split == 'development'])
    assert set(family[excluded_all_development]).isdisjoint(original_development_families)
    assert set(family[clean_reference]).isdisjoint(scale_families | set(family[dev]))
    assert np.array_equal(family, study.c.family[ids])
    lead = x.argmax(axis=1)
    eligible = dev & (lead == 4)
    assert set(family[eligible]).isdisjoint(family[held])
    panel = panels(study)[0][ids]

    def assess(arr, mask):
        error = abs(arr.max(axis=1) - y)
        top = arr[:, PRIMARY].argmax(axis=1)
        six = np.zeros((len(study.keys), 6))
        six[ids] = arr[:, PRIMARY]
        return dict(overall=stats(error[mask]),
                    groups={k: stats(error[v & mask]) for k, v in [
                        ('under_3', hard < 3), ('3_to_6', (hard >= 3) & (hard < 6)),
                        ('6_to_24', (hard >= 6) & (hard < 24)),
                        ('24_to_26', (hard >= 24) & (hard <= 26)), ('over_26', hard > 26),
                        *[(a, lead == j) for j, a in enumerate(AXES)]] if np.any(v & mask)},
                    primary_changes=int(np.sum((lead != arr.argmax(1)) & mask)),
                    review=int(roles(study, six)['winner']),
                    specialist=int(study.tags[ids][solo[ids], top[solo[ids]]].sum()),
                    returns=int(np.isin(top[panel], [3, 4]).sum()))

    # One predetermined candidate. Do not search on the 428 reference peaks.
    zcv = x.copy()
    rates_by_fold = []
    for f in range(5):
        tr, val = eligible & (fold != f), dev & (fold == f)
        assert set(family[tr]).isdisjoint(family[val])
        rates = fit(work, scaled[:, 1, 1], y, tr)
        zcv[val, 4] = np.round(price(scaled[val, 1, 1], work[val], rates), 2)
        rates_by_fold.append(rates.tolist())
    audit = transition_counts(set(md[eligible]))
    rates = fit(work, scaled[:, 1, 1], y, eligible, audit)
    current = price(scaled[..., 1], typical, rates)
    z = x.copy()
    z[:, 4] = np.round(current[:, 1], 2)
    native_chord = native(exe, ['--price', *rates], np.c_[scaled[:, 1, 1], work])
    cpp_diff = float(np.max(abs(current[:, 1] - native_chord)))
    assert cpp_diff < 1.e-9 and (np.diff(current, axis=1) >= 0.).all()
    assert (np.diff(scaled[..., 0], axis=1) >= 0.).all()
    baseline = assess(x, held)
    assert abs(baseline['overall']['mae'] - 55.23180862905593) < 1.e-8
    tested = assess(z, held)
    old_result = assess(old_candidate, held)
    assert abs(old_result['overall']['mae'] - 55.40456971219899) < 1.e-8
    scores_by_split = {}
    for name, mask in [('historical_428', held), ('family_disjoint_419', strict_held),
                       ('reference_family_disjoint', clean_reference),
                       ('outside_original_development', excluded_all_development)]:
        scores_by_split[name] = {
            label: stats(abs(arr[mask].max(1)-y[mask]))
            for label, arr in [('S', x), ('axis1805_0', old_candidate), ('regrip', z)]}
    with (HERE.parent / 'review/round1.tsv').open() as f:
        review = list(csv.DictReader(f, delimiter='\t'))
    review_changes = []
    j = {key: idx for idx, key in enumerate(md)}
    for row in review:
        i = j[row['md5']]
        a = AXES[PRIMARY[np.argmax(x[i, PRIMARY])]]
        b = AXES[PRIMARY[np.argmax(z[i, PRIMARY])]]
        if a != b:
            review_changes.append(dict(id=row['id'], title=row['title'], primary=row['primary'],
                                       previous=a, candidate=b, S=x[i].tolist(), new_CHORD=z[i, 4]))
    cases = []
    for a in ['CHORD', 'JACK', 'NOTES']:
        members = [r for r in review if a in r['primary'].split('+')]
        # Largest new action in each known role is a descriptive stress case.
        row = max(members, key=lambda r: np.linalg.norm(work[j[r['md5']]]))
        i = j[row['md5']]
        cases.append(dict(id=row['id'], title=row['title'], primary=row['primary'], work=work[i].tolist(),
                          S=x[i].tolist(), new_CHORD=z[i,4]))
    report = dict(clock_sha256=CLOCK_HASH, layout_device_combinations=12,
                  timed=len(ids), development=int(dev.sum()), fit_chord_leads=int(eligible.sum()),
                  fitted_configurations=1, fold_fits=5, full_fits=1, held=int(held.sum()),
                  fold_prices=rates_by_fold, full_prices=rates.tolist(), development_price_audit=audit,
                  development_S=stats(abs(x[dev].max(1)-y[dev])),
                  development_crossfit=stats(abs(zcv[dev].max(1)-y[dev])),
                  held_S=baseline, held_candidate=tested, real_cases=cases, review_changes=review_changes,
                  overlapping_legacy_families=len(shared),
                  overlap_development=int(np.sum(dev & np.isin(family, list(shared)))),
                  overlap_holdout=int(np.sum(held & ~strict_held)),
                  legacy_scale_training_charts=int(sum(scale_training)),
                  scale_training_in_419=int(sum(strict_held & scale_training[ids])),
                  scale_family_in_419=int(sum(strict_held & np.isin(family,list(scale_families)))),
                  scores_by_split=scores_by_split,
                  speed_charts=len(ids), speed_pairs=len(ids)*2, native_max_error=cpp_diff,
                  controls=controls(exe, rates))
    report['qualified'] = bool(
        report['development_crossfit']['mae'] < report['development_S']['mae']
        and all(tested['overall'][key] < baseline['overall'][key] for key in ('mae', 'median'))
        and all(tested[key] >= baseline[key] for key in ('review', 'specialist', 'returns')))
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
    print(json.dumps({k: report[k] for k in ['full_prices','development_crossfit','fit_chord_leads']}))
    print('S', baseline['overall'], '후보', tested['overall'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('exe', type=Path)
    parser.add_argument('out', type=Path)
    main(parser.parse_args())
