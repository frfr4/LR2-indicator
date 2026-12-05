"""Refit neutral kernel heads with the same fold's reproduced S prices fixed."""
import numpy as np
from scipy.linalg import cho_factor, cho_solve


def learn(kernel, latent, z, weight, f, j, spec, pop, y, train, ruler, aux, prices, paired=None):
    use = train & np.isfinite(y)
    extra = train & ~np.isfinite(y) & np.isfinite(aux[:, 0]) & (spec.aux > 0.)
    joint = use | extra
    mean, sigma = z[use].mean(0), z[use].std(0)
    scale = weight / np.where(sigma > 1e-8, sigma, 1.)
    center = (z[joint] - mean) * scale
    matrix = kernel(center, center, spec.gamma, spec.linear)
    base = (1. + 1000. / (pop[joint] + 1)) ** .30
    if extra.any():
        base[extra[joint]] *= (1. + 60. / aux[extra, 2]) / spec.aux
    base = base ** spec.gain
    target = np.where(use, y, aux[:, 0])[joint]
    target = np.c_[target, latent(target, ruler)]
    costs = f[joint]
    prices = np.array(prices, copy=True)
    expected = (3, 3 if paired is not None else 2)
    if prices.shape != expected or not np.isfinite(prices).all() or (prices < 0).any():
        raise ValueError("Fixed S price matrix shape/value changed")
    residual_target = target - costs @ prices[:, :2]
    diagonal = base
    for _ in range(4 if spec.robust else 1):
        alpha = cho_solve(cho_factor(matrix + np.diag(spec.ridge * diagonal)), residual_target)
        error = residual_target - matrix @ alpha
        if spec.robust:
            diagonal = base * np.hypot(1., error[:, 0] / ((1. + j) * spec.robust))
    if paired is not None:
        both = use[joint] & np.isfinite(paired[joint])
        gap = paired[joint][both] - y[joint][both]
        if (gap < 0).any():
            raise ValueError("Negative paired reference gap")
        k = matrix[both][:, both]
        target = np.log(gap + .05) + np.arcsinh(costs[both]) @ prices[:, 2]
        diagonal = base[both]
        for _ in range(4):
            coefficient = cho_solve(cho_factor(k + np.diag(.25 * diagonal)), target)
            diagonal = base[both] * np.hypot(1., (target - k @ coefficient) / .5)
        third = np.zeros(len(alpha)); third[both] = coefficient
        alpha = np.c_[alpha, third]
    if not np.isfinite(alpha).all():
        raise ValueError("Non-finite fixed-price fit")
    return mean, scale, center, alpha, prices
