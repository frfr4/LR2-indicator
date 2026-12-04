"""Diagnose label coverage after freezing U. Never write a personal row or an inferred label."""
import numpy as np
from engine import ROOT, load, redirect, save
from evaluate_t import tables
from players_fit import joined, borrowed, expit
from training import latent


def weighted_delta(numerator, denominator, family, rng):
    _, inv = np.unique(family, return_inverse=True)
    a = np.bincount(inv, weights=numerator)
    b = np.bincount(inv, weights=denominator)
    sample = rng.integers(0, len(a), size=(5000, len(a)))
    delta = a[sample].sum(1) / b[sample].sum(1)
    return [len(a), *np.quantile(delta, [.025, .975]).round(7)]


def probability(d, models, u, i, lamp, skills):
    # Original analysis used published item slopes where available, and a common
    # development slope elsewhere. Here both strata use the SAME development slope.
    rows = []
    rng = np.random.default_rng(530210)
    with np.load('s_aux_-1.npz') as aux:
        for j, name in enumerate(('easy', 'hard')):
            x, n = skills[j]
            scale = np.median(aux[name][np.isfinite(aux[name][:, 0]), 3])
            use = n[u] >= 8
            outcome = lamp[use] >= 2 + 2*j
            items, ability = i[use], x[u[use]]
            count = np.bincount(items, minlength=len(d['dev']))
            def loss(model):
                p = expit(scale*(ability-latent(model[:, j], d['m'])[items]))
                return np.bincount(items, weights=(p-outcome)**2, minlength=len(count))
            a, b = map(loss, models)
            for known in (True, False):
                eligible = (~d['dev'] & (np.isfinite(d['Y'][:, j]) == known) & (count > 0))
                for label, group in [('all', count > 0), ('1-499', count < 500),
                                     ('500-1499', (count >= 500) & (count < 1500)),
                                     ('1500+', count >= 1500)]:
                    sel = eligible & group
                    if not np.any(sel):
                        continue
                    c = count[sel]
                    values = [v[sel].sum()/c.sum() for v in (a, b)]
                    values += [np.mean(v[sel]/c) for v in (a, b)]
                    ci = weighted_delta((b-a)[sel], c, d['family'][sel], rng)
                    rows.append([name, 'rated' if known else 'unrated', label, len(c), c.sum(),
                                 np.median(c), round(scale, 6), *np.round(values, 7), *ci])
    save('support.tsv', ['lamp', 'group', 'records_per_chart', 'charts', 'records', 'median_records',
         'slope', 'S_brier', 'U_brier', 'S_chart_mean', 'U_chart_mean', 'families',
         'delta_family_p025', 'delta_family_p975'], rows)


def missing_label_check(d, u, i, lamp, skills):
    # Hide both published targets, using players whose skill is measured on other
    # families. Paired full and downsampled fits control for which charts survive.
    available = ~d['dev'] & np.isfinite(d['Y']).all(1)
    common = available[i] & (skills[0][1][u] >= 8) & (skills[1][1][u] >= 8)
    u, i, lamp = u[common], i[common], lamp[common]
    order = np.argsort(i, kind='stable')
    blocks = np.split(order, np.flatnonzero(np.diff(i[order]))+1)
    blocks = [b for b in blocks if len(b) >= 200]
    def fit(idx):
        pred = []
        for j, (x, n) in enumerate(skills):
            z = borrowed(d, u[idx], i[idx], lamp[idx] >= 2+2*j, available, x, n)[0]
            pred.append(z)
        return np.column_stack(pred)
    def series(a):
        return np.column_stack((a, a[:, 1]-a[:, 0]))
    reference = series(d['Y'])
    full = series(fit(np.concatenate(blocks)))
    rng = np.random.default_rng(530211)
    rows = []
    for repeat in range(1, 11):
        reduced = series(fit(np.concatenate([rng.choice(b, size=200, replace=False) for b in blocks])))
        usable = np.isfinite(full).all(1) & np.isfinite(reduced).all(1)
        assert np.all(available[usable])
        for j, name in enumerate(['easy', 'hard', 'gap']):
            target = reference[usable, j]
            row = [repeat, name, len(blocks), usable.sum(), round(target.mean(), 6)]
            for data in (full, reduced):
                err = data[usable, j]-target
                row.extend(np.round([err.mean(), abs(err).mean(), np.median(abs(err))], 6))
            rows.append(row)
    save('proxy_check.tsv', ['draw', 'target', 'eligible', 'paired', 'reference_mean',
         'full_bias', 'full_mae', 'full_median', 'sample200_bias', 'sample200_mae', 'sample200_median'], rows)


def main():
    redirect(ROOT)
    d = load()
    u, i, lamp = joined(d)
    selected = ~d['dev'][i]
    held = u[selected], i[selected], lamp[selected]
    skills = []
    for name in ('easy', 'hard'):
        with np.load(f's_skill_{name}.npz') as data:
            skills.append((data['x'], data['count']))
    probability(d, tables(d, ROOT / 'charts-v53u.tsv.gz'), *held, skills)
    missing_label_check(d, *held, skills)


if __name__ == '__main__':
    main()
