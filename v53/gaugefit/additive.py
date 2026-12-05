"""Keep the S similarity function intact when adding physical coordinates.

The extra RBF is centered at the zero vector in standardized feature space.
This is a positive semidefinite feature-map difference, not a subtraction from
an output score. A nonnegative weighted sum with S preserves both kernel
spaces and avoids the implicit multiplication of RBF similarities caused by
concatenating the new coordinates into one Euclidean distance.
"""
from __future__ import annotations

from functools import partial
from types import FunctionType

import numpy as np
from scipy.spatial.distance import cdist

import search


def kernel(a, b, gamma, linear, strength, original=163):
    base = search.kernel(a[:, :original], b[:, :original], gamma, linear)
    if strength == 0:
        return base
    x, y = a[:, original:], b[:, original:]
    xx = np.einsum("ij,ij->i", x, x)
    yy = np.einsum("ij,ij->i", y, y)
    centered = (np.exp(-gamma * cdist(x, y, "sqeuclidean"))
                - np.exp(-gamma * xx)[:, None]
                - np.exp(-gamma * yy)[None, :] + 1.)
    return base + strength ** 2 * (centered + linear * (x @ y.T))


def operations(strength):
    # Give the unchanged S loss solver a private kernel binding. No module
    # globals are mutated, so the R baseline always uses the original kernel.
    replacement = partial(kernel, strength=strength)
    result = []
    for function in (search.learn, search.infer):
        scope = dict(function.__globals__)
        scope["kernel"] = replacement
        adapted = FunctionType(function.__code__, scope, function.__name__,
                               function.__defaults__, function.__closure__)
        adapted.__kwdefaults__ = function.__kwdefaults__
        result.append(adapted)
    return tuple(result)
