"""Frozen alternative recovery costs and recovery-head link, without score caps."""
from __future__ import annotations
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import nnls


def miss_allowance(heads, total):
    # Perfect course starts at20 and needs80. One MISS loses4.8 plus its
    # foregone successful gain. Actual time ordering/caps remain in baseline.
    gain = 1.2 * total / heads
    return np.maximum(1.2 * total - 60., 0.) / (4.8 + gain)


def margin_cost(d):
    heads = np.rint(np.expm1(d["Z"][0, :, 1]))
    normal = np.trunc(d["L"][:, 35])
    actual = np.where(d["L"][:, 34] >= 1, np.trunc(d["L"][:, 34]), normal)
    assert (heads > 0).all() and (normal > 0).all() and (actual > 0).all()
    return np.log1p(miss_allowance(heads, normal)) - np.log1p(miss_allowance(heads, actual))


def motion(d, gauge):
    h = d["hand"]
    assert h.shape[1:] == (6, 2, 6, 10) and (h >= 0).all()
    effort = h[:, :, :, 1, 8]
    burst = np.log1p(h[:, :, :, 5 if gauge == 0 else 2, 8] /
                    (1. + h[:, :, :, 1 if gauge == 0 else 0, 8]))
    returning = np.log1p(h[:, :, :, 1, 1]) / (1. + np.log1p(effort))
    wheel = np.log1p(h[:, :, :, 1, 7]) / (1. + np.log1p(effort))
    # Keep the two devices separate; all six fixed layouts contribute equally.
    return np.stack((burst, returning, wheel), axis=-1).mean(axis=1).reshape(len(h), 6)


def costs(d, mode):
    old = d["F"]
    if mode in ("S", "RECOVERY_LINK"):
        return old
    if mode in ("MARGIN", "MARGIN_LINK"):
        extra = np.stack((margin_cost(d), np.zeros(len(d["md"]))))[:, :, None]
    elif mode == "MOTION_COST":
        extra = np.stack([(old[j, :, :, None] * motion(d, j)[:, None, :]).reshape(len(d["md"]), 18)
                          for j in (0, 1)])
    else:
        raise ValueError("Unspecified candidate: " + mode)
    value = np.concatenate((old, extra), axis=2)
    assert np.array_equal(value[:, :, :3], old) and np.isfinite(value).all()
    return value


def inverse_softplus(value):
    if not (value > 0).all():
        raise ValueError("Positive recovery supervision is required")
    return value + np.log(-np.expm1(-value))


def learn_link(original, kernel, z, weight, f, j, spec, pop, y, dev, ruler, aux, paired=None):
    if paired is None:
        return original(z, weight, f, j, spec, pop, y, dev, ruler, aux, paired)
    mu, scale, centers, alpha, cost = original(z, weight, f, j, spec, pop, y, dev, ruler, aux, None)
    use = dev & np.isfinite(y)
    extra = dev & ~np.isfinite(y) & np.isfinite(aux[:, 0]) & (spec.aux > 0.)
    joint = use | extra
    base = (1. + 1000. / (pop[joint] + 1)) ** .30
    if extra.any():
        base[extra[joint]] *= (1. + 60. / aux[extra, 2]) / spec.aux
    base = base ** spec.gain
    both = use[joint] & np.isfinite(paired[joint])
    gap = paired[joint][both] - y[joint][both]
    assert (gap >= 0).all()
    label = inverse_softplus(gap + .05)
    matrix = kernel(centers[both], centers[both], spec.gamma, spec.linear)
    gauge_cost = np.arcsinh(f[joint][both])
    diagonal = base[both]
    for _ in range(4):
        chol = cho_factor(matrix + np.diag(.25 * diagonal))
        yt = cho_solve(chol, label)
        ft = cho_solve(chol, gauge_cost)
        root = np.linalg.cholesky(gauge_cost.T @ ft + np.eye(gauge_cost.shape[1]))
        price = nnls(root.T, np.linalg.solve(root, -gauge_cost.T @ yt))[0]
        coefficient = yt + ft @ price
        diagonal = base[both] * np.hypot(1., (label - matrix @ coefficient + gauge_cost @ price) / .5)
    third = np.zeros(len(alpha)); third[both] = coefficient
    return mu, scale, centers, np.c_[alpha, third], np.c_[cost, price]


def infer_link(original, kernel, z, f, model, spec):
    mu, scale, centers, alpha, cost = model
    if alpha.shape[1] != 3:
        return original(z, f, model, spec)
    # Preserve the two existing lamp coordinates exactly. Only advantage uses
    # an unbounded, positive, linear-tail link instead of exponentiation.
    plain = original(z, f, (mu, scale, centers, alpha[:, :2], cost[:, :2]), spec)
    argument = kernel((z - mu) * scale, centers, spec.gamma, spec.linear) @ alpha[:, 2]
    argument -= np.arcsinh(f) @ cost[:, 2]
    return np.c_[plain, np.logaddexp(0., argument)]
