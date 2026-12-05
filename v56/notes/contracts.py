"""Fail-closed numeric and row contracts for NOTES research, without targets.

The public functions accept synthetic arrays; private observations are not
required to test rejection. No optimizer, score adjustment, or metric lives here.
"""
import hashlib
import numpy as np


def finite_array(name, value, shape, *, nonnegative=False):
    array = np.asarray(value, dtype=float)
    if array.shape != tuple(shape):
        raise ValueError(f"{name}: expected shape {tuple(shape)}, got {array.shape}")
    if not np.all(np.isfinite(array)):
        raise ValueError(f"{name}: NaN or infinity is not an observation")
    if nonnegative and np.any(array < 0):
        raise ValueError(f"{name}: negative value violates nonnegative input/output")
    return array


def require_ids(name, actual, expected):
    array = np.asarray(actual)
    reference = np.asarray(expected)
    if array.ndim != 1 or reference.ndim != 1 or array.shape != reference.shape:
        raise ValueError(f"{name}: missing or extra rows")
    if any(not isinstance(x, str) or not x for x in array.tolist()+reference.tolist()):
        raise ValueError(f"{name}: expected nonempty string identities")
    if len(set(array.tolist())) != len(array) or len(set(reference.tolist())) != len(reference):
        raise ValueError(f"{name}: duplicate row identity")
    if not np.array_equal(array, reference):
        raise ValueError(f"{name}: row identity or order differs")
    return array


def require_primary(value, count):
    primary = np.asarray(value)
    if primary.dtype.kind != "b" or primary.shape != (count, 6):
        raise ValueError("primary: expected a boolean [chart, six skill] mask")
    if np.any(primary.sum(1) == 0) or np.any(primary.sum(1) == 6):
        raise ValueError("primary: each chart needs a declared and a comparison role")
    return primary


def require_family_folds(ids, families, folds):
    count = len(ids)
    require_ids("family row identities", ids, ids)
    family = np.asarray(families)
    fold = finite_array("family folds", folds, (count,))
    if family.shape != (count,) or any(not isinstance(x, str) or not x for x in family.tolist()):
        raise ValueError("families: missing or invalid family")
    if np.any(fold != np.floor(fold)) or np.any((fold < 0) | (fold >= 5)):
        raise ValueError("family folds: expected integer fold from 0 through 4")
    expected = np.array([int(hashlib.sha256(("v55/notes/family/" + f).encode()).hexdigest()[:8], 16) % 5
                         for f in family])
    if not np.array_equal(fold, expected):
        raise ValueError("family folds: deterministic frozen assignment differs")
    for held in range(5):
        use = fold != held
        if not use.any() or use.all():
            raise ValueError("family folds: empty training or held-out fold")
        if set(family[use]) & set(family[~use]):
            raise ValueError("family folds: one original family crosses the boundary")
    return fold.astype(int)


def require_prediction_bundle(bundle, expected_ids, *, catalogue=False):
    require_ids("prediction identities", bundle["ids"], expected_ids)
    count = len(expected_ids)
    if catalogue:
        finite_array("catalogue NOTES raw", bundle["notes_raw"], (count,), nonnegative=True)
        finite_array("catalogue scores", bundle["scores"], (count, 8), nonnegative=True)
    else:
        for name in ("direct_raw", "oof_raw"):
            finite_array(name, bundle[name], (count,), nonnegative=True)
        for name in ("direct_scores", "oof_scores"):
            finite_array(name, bundle[name], (count, 8), nonnegative=True)
