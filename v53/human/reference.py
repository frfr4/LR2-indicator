"""Reference action distributions measured on charts at the margin of a player's ability."""
import numpy as np
from sklearn.isotonic import IsotonicRegression

from demand import GROUPS
from observed import GRID
from player_check import latent

GRADES = np.arange(3, 27)
MIN_EFFECTIVE_CHARTS = 20


def local_weights(count, successes, reliable, mapping):
    """Each chart gets at most one vote. Both lamp outcomes must occur near this skill."""
    center = latent(GRADES, mapping)
    width = np.maximum(.15, (latent(GRADES+1, mapping)-latent(GRADES-1, mapping))/2)
    # A compact kernel keeps a skill with no nearby players visibly unsupported.
    kernel = np.maximum(0., 1. - abs(GRID[:, None] - center) / (1.5 * width))
    n = count @ kernel
    won = successes @ kernel
    lost = n - won
    p = (won + .5)/(n + 1.)
    return np.where(reliable[:, None] & (won >= 1) & (lost >= 1),
                    n/(n+8.) * 4*p*(1.-p), 0.)


def percentile_lookup(values, weight):
    sorted_indices = np.argsort(values, kind="stable")
    active = sorted_indices[values[sorted_indices] > 0]
    taken = weight[active, :]
    if len(active) == 0:
        return np.full(len(GRADES), np.nan), np.zeros(len(GRADES))
    cumulative = np.cumsum(taken, axis=0)
    total = cumulative[-1]
    eff = total**2 / np.maximum(1.e-12, (taken*taken).sum(axis=0))
    locations = (cumulative >= .9*total).argmax(axis=0)
    return np.where(eff >= MIN_EFFECTIVE_CHARTS, values[active[locations]], np.nan), eff


def references(raw, weights):
    quantiles, effective = zip(*(percentile_lookup(column, weights) for column in raw.T))
    original = np.array(quantiles).T
    ess = np.array(effective).T
    fitted = original.copy()
    for i, observed in enumerate(original.T):
        supported = np.isfinite(observed)
        if supported.sum() >= 2:
            fitted[supported, i] = IsotonicRegression(increasing=True).fit_transform(
                GRADES[supported], observed[supported], sample_weight=ess[supported, i])
    return fitted, original, ess


def pressures(raw, groups, ref):
    """Report the heaviest measured action in each group relative to its own reference."""
    fractions = np.divide(raw, ref, where=np.isfinite(ref), out=np.full_like(raw, np.nan))
    fractions[raw == 0] = 0.
    scores = np.zeros((len(raw), len(GROUPS)))
    limiting = np.full(scores.shape, -1, int)
    for i, group in enumerate(GROUPS):
        idx = np.flatnonzero(groups == group)
        columns = fractions[:, idx]
        best = np.argmax(np.nan_to_num(columns, nan=-1.), axis=1)
        val = columns[np.arange(len(raw)), best]
        # An active unreferenced action makes the group's pressure indeterminate.
        missing = np.isnan(columns).any(axis=1)
        scores[:, i] = np.where(missing, np.nan, val)
        limiting[:, i] = np.where((val > 0) & ~missing, idx[best], -1)
    return scores, limiting
