"""Shrink new interaction prices by their training-only effective support."""
from __future__ import annotations
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import nnls


def penalties(matrix):
    """The original three prices retain penalty1; new columns use N/n_eff."""
    result = np.ones(matrix.shape[1])
    squared = matrix[:, 3:] ** 2
    square_sum, fourth_sum = squared.sum(0), (squared ** 2).sum(0)
    effective = np.divide(square_sum ** 2, fourth_sum, out=np.zeros_like(square_sum), where=fourth_sum > 0)
    result[3:] = len(matrix) / np.maximum(effective, 1.)
    assert np.isfinite(result).all() and (result > 0).all()
    return result


def learn(kernel, latent, z, weight, f, j, spec, pop, y, dev, ruler, aux, paired=None):
    use = dev & np.isfinite(y)
    extra = dev & ~np.isfinite(y) & np.isfinite(aux[:, 0]) & (spec.aux > 0.)
    joint = use | extra
    mu = z[use].mean(0); sigma = z[use].std(0)
    scale = weight / np.where(sigma > 1e-8, sigma, 1.)
    centers = (z[joint] - mu) * scale
    gram = kernel(centers, centers, spec.gamma, spec.linear)
    base = (1. + 1000. / (pop[joint] + 1)) ** .30
    if extra.any():
        base[extra[joint]] *= (1. + 60. / aux[extra, 2]) / spec.aux
    base = base ** spec.gain
    diagonal = base
    target = np.where(use, y, aux[:, 0])[joint]
    target = np.c_[target, latent(target, ruler)]
    F = f[joint]
    penalty = np.diag(penalties(F))
    for _ in range(4 if spec.robust else 1):
        chol = cho_factor(gram + np.diag(spec.ridge * diagonal))
        solved = cho_solve(chol, np.c_[target, F])
        y0, f0 = solved[:, :2], solved[:, 2:]
        root = np.linalg.cholesky(F.T @ f0 + penalty)
        cost = np.array([nnls(root.T, np.linalg.solve(root, v))[0] for v in (F.T @ y0).T]).T
        alpha = y0 - f0 @ cost
        error = target - gram @ alpha - F @ cost
        if spec.robust:
            diagonal = base * np.hypot(1., error[:, 0] / ((1. + j) * spec.robust))
    if paired is not None:
        both = use[joint] & np.isfinite(paired[joint])
        K = gram[both][:, both]
        gap = paired[joint][both] - y[joint][both]
        assert (gap >= 0).all()
        label = np.log(gap + .05)
        G = np.arcsinh(F[both])
        diagonal = base[both]
        paired_penalty = np.diag(penalties(G))
        for _ in range(4):
            chol = cho_factor(K + np.diag(.25 * diagonal))
            yt = cho_solve(chol, label); ft = cho_solve(chol, G)
            root = np.linalg.cholesky(G.T @ ft + paired_penalty)
            price = nnls(root.T, np.linalg.solve(root, -G.T @ yt))[0]
            coefficient = yt + ft @ price
            diagonal = base[both] * np.hypot(1., (label - K @ coefficient + G @ price) / .5)
        third = np.zeros(len(alpha)); third[both] = coefficient
        alpha = np.c_[alpha, third]; cost = np.c_[cost, price]
    assert (cost >= 0).all() and np.isfinite(alpha).all()
    return mu, scale, centers, alpha, cost
