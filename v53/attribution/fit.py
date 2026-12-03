"""Fit six continuous corrections under primary, secondary and co-primary constraints."""
import sys

import numpy as np
from scipy.optimize import minimize
from sklearn.model_selection import GroupKFold

from data import HERE, NAMES, Data, PRIMARY


def roles(data):
    primary = np.zeros((len(data.keys), 6), dtype=bool)
    secondary = np.zeros_like(primary)
    mentioned = np.zeros_like(primary)
    for i, (_, top, support, memo) in data.votes.items():
        for group, names in ((primary, top), (secondary, support)):
            for name in names:
                group[i, NAMES.index(name)] = True
        for name in ("TECH", "JACK", "DELAY"):
            if (name == "TECH" or not top) and name.lower() in memo.lower():
                mentioned[i, NAMES.index(name)] = True
    return primary, secondary, mentioned & ~secondary


def evidence(x):
    # Same order and contact priors as attribution.hpp. Unknown timelines have
    # all-zero contact features, so this step leaves the older estimates intact.
    raw = x[:, :6].copy()
    multi, flow, single, split = x[:, 23:27].T
    grip, fixed = x[:, 29:31].T
    raw[:, 0] = np.maximum(raw[:, 0], 1.26 * np.sqrt(multi * flow))
    raw[:, 1] = np.maximum(raw[:, 1], np.minimum(.70, .03*x[:, 36] + 1.65*x[:, 32]))
    raw[:, 2] = np.maximum(raw[:, 2], np.minimum(.95, .89*np.sqrt(single) + 1.2*split))
    raw[:, 3] = np.maximum(raw[:, 3], 1.24*np.tanh(np.maximum(0., x[:, 34]-3.5)/1.6))
    raw[:, 4] = np.maximum(raw[:, 4], np.minimum(.98, .74*np.sqrt(grip) + .62*fixed))
    return raw


def design(x, mean, scale, timed):
    z = np.clip((x - mean) / scale, -2.5, 2.5)
    z[~timed, 23:] = 0.
    z[:, :6] *= .8
    return np.column_stack([np.full(len(z), .45), z / np.sqrt(z.shape[1])])


def _fit(data, x, train, ridge):
    mean, scale = x[train].mean(0), x[train].std(0).clip(.00001)
    design_all = design(x, mean, scale, data.timed)
    z = design_all[train]
    prior = evidence(x[train])
    primary, secondary, notes = (values[train] for values in roles(data))
    partial = notes & ~primary.any(axis=1, keepdims=True)
    # Non-mentions are uncertain. Penalize an unusually high unmentioned
    # axis softly rather than interpreting a blank as evidence of zero effort.
    target = np.minimum(prior, .58)
    target[secondary] = .70
    target[notes] = .88
    target[partial] = .95
    target[primary] = 1.
    importance = np.where(primary | secondary, 4., np.where(notes, 6., .65))
    # Ordered pairs are scored independently, including more than two primaries.
    margin = np.where(primary[:, None, :], -.055, .20)
    # When the only guidance is a named style (such as tech jack), keep
    # the named components close without choosing a winner between them.
    partial_margin = np.where(partial[:, None, :], -.07, .16)
    auxiliary = secondary[:, :, None] & ~(primary | secondary | notes)[:, None, :]

    # A development-table tag is weak positive evidence in the summary-only
    # view. Exclude every ballot family from these regularization examples.
    keep = (data.c.split == "development") & ~np.isin(data.c.family, data.c.family[data.reviewed])
    weak = np.array([[name in tags for name in NAMES] for tags in data.c.labels])[keep]
    summary = design_all[keep].copy()
    summary[:, 24:] = 0.
    strength = .01 * (.35 + 12*weak)
    shift = .90 * weak * np.maximum(0., 1.04 - x[keep, :6])
    gram = np.array([summary.T @ (summary * weight[:, None]) for weight in strength.T])
    rhs = summary.T @ (strength * shift)

    def loss(flat):
        weights = flat.reshape(z.shape[1], 6)
        values = prior + z @ weights
        diff = values - target
        gap = values[:, None, :] - values[:, :, None]
        violation = np.maximum(0., gap + margin) * primary[:, :, None]
        unordered = np.maximum(0., gap + partial_margin) * partial[:, :, None]
        support = np.maximum(0., gap + .03) * auxiliary
        penalty = np.sum(violation**2 + unordered**2 + .25*support**2)
        slope = violation + unordered + .25*support
        grad = importance * diff + 18.*(slope.sum(1) - slope.sum(2))
        regular = np.einsum("ajk,ka->ja", gram, weights)
        value = (np.sum(importance * diff**2) + 18.*penalty + ridge*np.sum(weights**2)
                 + np.sum(weights * (regular - 2*rhs))) * .5
        return value, (z.T @ grad + ridge*weights + regular - rhs).ravel()

    solution = minimize(loss, np.zeros(z.shape[1]*6), method="L-BFGS-B", jac=True,
                        options={"maxiter": 500, "ftol": 1.e-10})
    if not solution.success:
        raise ValueError(solution.message)
    return mean, scale, solution.x.reshape(-1, 6)


def fit(data, x, train):
    center, spread, full = _fit(data, x, train, .45)
    # Learn the provisional view from the *same* training families, hiding
    # event order even during training. Constant columns standardize to zero.
    masked = x.copy()
    masked[:, 23:] = 0.
    _, _, summary = _fit(data, masked, train, 1.8)
    assert not summary[24:].any()
    return center, spread, full, summary[:24]


def predict(data, measurements, model, *, hide_order=False):
    if hide_order:
        measurements = measurements.copy()
        measurements[:, 23:] = 0.
    timed = np.zeros_like(data.timed) if hide_order else data.timed
    x = measurements[:, :38]
    diversity, flow_peak, solo_peak, moving_anchor, interrupted = measurements[:, 38:].T
    mean, scale, weights, summary = model
    z = design(x, mean, scale, timed)
    corrected = evidence(x) + np.where(timed[:, None], z @ weights, .65*(z[:, :24] @ summary))
    out = np.maximum(.40*x[:, :6], corrected)
    out[:, 0] = np.maximum(out[:, 0], 1.15*np.sqrt(x[:, 23]*x[:, 24])*(1.-x[:, 27]))
    out[:, 0] *= np.minimum(1., 10*x[:, 9])
    out[:, 3] *= np.minimum(1., 20*(x[:, 3]+x[:, 18]+x[:, 13]))
    out[:, 4] *= np.minimum(1., 15*x[:, 13])
    out[:, 5] *= np.minimum(1., 8*x[:, 5])
    out[x[:, 1] == 0., 1] = 0.
    blend = np.where(timed, diversity, 1.)[:, None]
    out = x[:, :6] + blend*(out - x[:, :6])
    out[:, 1] = np.maximum(out[:, 1], .78*(1.-np.exp(-interrupted/1.8)))
    out[:, 3] *= 1.-.25*x[:, 28]*(1.-diversity)/(1.+moving_anchor)
    mixed = .96 * (1.-np.exp(-np.minimum(flow_peak, solo_peak)/3.))
    out[:, 0] = np.maximum(out[:, 0], mixed)
    out[:, 3] = np.maximum.reduce((out[:, 3], mixed, 1.12*moving_anchor/(120.+moving_anchor)))
    high = out.max(1)
    grip = .94*x[:, 4]*np.sqrt(x[:, 28]/np.maximum(1.e-12, x[:, 27]))/(1.+moving_anchor/2000.)
    out[:, 4] = np.maximum(out[:, 4], high*grip)
    out[:, 5] = np.maximum(out[:, 5], high*.94*x[:, 5]*(-np.expm1(-8.*x[:, 20])))
    height = data.d[:, PRIMARY].max(1, keepdims=True)
    return np.round(out * height / np.maximum(1.e-12, out.max(1, keepdims=True)), 2)


def export(model):
    mean, scale, weights, summary = model
    def values(row):
        return ", ".join(format(value, ".17g") for value in row)
    lines = ["#pragma once", "namespace chart_radar::v53::attribution {",
             "inline constexpr Features center{" + values(mean) + "};",
             "inline constexpr Features spread{" + values(scale) + "};",
             "inline constexpr Relative weights[] = {"]
    lines.extend("    {" + values(row) + "}," for row in weights)
    lines.extend(["};", "inline constexpr Relative summaryWeights[] = {"])
    lines.extend("    {" + values(row) + "}," for row in summary)
    lines.extend(["};", "}", ""])
    (HERE / "weights.hpp").write_text("\n".join(lines))


def cross_validate(data, measurements):
    indices = data.reviewed
    folds = GroupKFold(n_splits=5)
    out = np.zeros((len(indices), 6))
    blind = np.zeros_like(out)
    assignment = np.zeros(len(indices), dtype=int)
    for fold, (learn, test) in enumerate(folds.split(indices, groups=data.c.family[indices])):
        model = fit(data, measurements[:, :38], indices[learn])
        out[test] = predict(data, measurements, model)[indices[test]]
        blind[test] = predict(data, measurements, model, hide_order=True)[indices[test]]
        assignment[test] = fold
    return out, blind, assignment


if __name__ == "__main__":
    data = Data()
    x = data.replay(sys.argv[1])[:, :38]
    export(fit(data, x, data.reviewed))
