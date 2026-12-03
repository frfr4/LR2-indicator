"""Fit positive per-action responses. Only the training loss compares skills."""
import sys

import numpy as np
from scipy.optimize import minimize
from sklearn.model_selection import GroupKFold

from inputs import HERE, Study
from exercises import drills
from calibration import knots, convert, context, fit_context, estimate

def provisional(d, x):
    m = d.c.motion
    # Keyboard-only pressure percentiles (3 observation scales x 8 channels).
    pressure = np.expm1(m[:,165:285]).reshape(len(m),3,8,5)
    keys, _, _, rapid, chord, within, shared, change = (
        pressure[:,:,a,1:].reshape(len(m),12) for a in range(8))
    reach = m[:,21:93].reshape(len(m),12,6)
    out = np.zeros_like(x)
    def store(axis, *values):
        block = np.column_stack(values)
        out[:,axis,:block.shape[1]] = block
    # Local stroke detectors in the measured archive, before any score shaping.
    store(0, np.sqrt(chord*change), np.sqrt(chord*keys), within, reach[:,4,:4])
    store(1, m[:,9], m[:,106:112], m[:,9,None]*np.sqrt(keys), reach[:,5,:], np.sqrt(m[:,9]*reach[:,1,1]))
    store(2, m[:,10], change, m[:,10,None]*np.sqrt(change), np.sqrt(m[:,10,None]*keys))
    store(3, m[:,11], rapid, shared, reach[:,2], m[:,106:112], m[:,17])
    store(4, m[:,12], m[:,18], reach[:,3], np.sqrt(shared*chord), np.sqrt(within*shared), m[:,116])
    out[:,5] = x[:,5]
    return out


def basis(x):
    # Nondecreasing, zero at the origin, no intercept.
    linear = np.minimum(x, 1.)+np.log1p(np.maximum(0., x-1.))
    return np.concatenate([np.sqrt(x), linear, 2*x*x/(1.+x*x), 3*x/(2+x)], axis=2)


def apply(x, model, pressure=None):
    scale, coef, gain, exponent, mapping, timed = model
    value = np.einsum("ijk,jk->ij", basis(x/scale), coef)
    raw = gain*value**exponent
    if timed:
        return np.round(convert(raw, mapping),2)
    return estimate(pressure, raw, mapping, basis)


def train(d, x, ids, exercises=None):
    timed = exercises is not None
    # The two earlier user examples are disjoint from all round-one folds.
    ids = np.r_[ids, d.examples]
    prior = np.isin(ids, d.examples)
    scale = np.maximum(.001, np.quantile(x[ids], .85, axis=0)+.2*x[ids].max(0))
    ref = np.where(np.isfinite(d.ruler[ids]), d.ruler[ids], d.e[ids].max(1))
    z = basis(x[ids]/scale)*(500/ref[:,None,None])
    primary, secondary, memo = d.p[ids], d.s[ids], d.note[ids]
    partial = memo & ~primary.any(1, keepdims=True)
    target = np.where(primary, 1., np.where(secondary, .73, np.where(memo, .85, .50)))
    importance = np.where(primary, 3., np.where(secondary, .65, np.where(memo, 1., .09)))
    margin = np.where(primary[:,None,:], -.075, .14 if timed else .12)
    target[prior[:,None] & secondary] = .91
    importance[prior[:,None] & secondary] = 30.
    margin = np.broadcast_to(margin, (len(ids),1,6)).copy()
    margin[prior,0,:] = np.where(secondary[prior], .035, margin[prior,0,:])
    memo_margin = np.where(partial[:,None,:], -.12, .06)
    order = secondary[:,:,None] & ~(primary | secondary | memo)[:,None,:]
    penalty = 45. if timed else 25.
    ridge = .6 if timed else .5
    if timed:
        motion, tags = exercises
        dz = basis(motion/scale)
        dm = np.where(tags[:,None,:], -.03, .24)
        # Same tempo and duration. Repeating two keys still requires the
        # sustained re-strike of each finger. Only rank the matching drills.
        solo, fixed = np.arange(3,len(tags),12), np.arange(4,len(tags),12)
        assert tags[solo,3].all() and tags[fixed,4].all()

    def objective(flat):
        u = flat.reshape(6,-1)
        raw = np.einsum("ijk,jk->ij", z, u)
        v = np.log(raw+.04)
        err = v-np.log(target+.04)
        gap = v[:,None,:]-v[:,:,None]
        rank = np.maximum(0, gap+margin)*primary[:,:,None]
        # Earlier exemplars specify the leading action and a strong companion.
        example_gap = np.maximum(0, -gap-.14)*primary[:,:,None]*secondary[:,None,:]*prior[:,None,None]
        style = np.maximum(0, gap+memo_margin)*partial[:,:,None]
        support = np.maximum(0, gap+.025)*order
        rank_weight = np.where(prior[:,None,None], 5., 1.)
        slope = rank_weight*rank+.5*style+.12*support-5.*example_gap
        grad = (importance*err + penalty*(slope.sum(1)-slope.sum(2)))/(raw+.04)
        loss = (importance*err**2+penalty*(rank_weight*rank**2+5.*example_gap**2+.5*style**2+.12*support**2).sum(2)).sum()
        cost = loss+ridge*(u**2).sum()
        delta = np.einsum("ijk,ij->jk", z, grad)+ridge*u
        if timed:
            # Synthetic contrasts supply ordering only, never a target score.
            dv = np.einsum("ijk,jk->ij", dz, u)
            lv = np.log(.04+dv)
            violation = np.maximum(0, lv[:,None,:]-lv[:,:,None]+dm)*tags[:,:,None]
            slope = (violation.sum(1)-violation.sum(2))/(.04+dv)
            order_gap = np.maximum(0, lv[solo,3]-lv[fixed,4])
            slope[solo,3] += order_gap/(.04+dv[solo,3])
            slope[fixed,4] -= order_gap/(.04+dv[fixed,4])
            cost += penalty*20*(order_gap**2).sum()
            cost += penalty*20*(violation**2).sum()
            delta += penalty*20*np.einsum("ijk,ij->jk", dz, slope)
        return cost/2, delta.ravel()

    result = minimize(objective, np.full(6*z.shape[2], 1/z.shape[2]), jac=True,
                      method="L-BFGS-B", bounds=[(0,None)]*(6*z.shape[2]),
                      options={"maxiter":4000, "ftol":1.e-8})
    if not result.success:
        raise RuntimeError(result.message)
    coef = result.x.reshape(6,-1)
    # Learn one monotone conversion on training families. At inference each
    # axis uses its own value and a fixed point curve, never a chart maximum.
    if timed:
        take = ids
        weight = .45
    else:
        take = d.high & d.other & (d.c.split=="development")
        ref = d.ruler[take]
        weight = 1.
    observed = np.einsum("ijk,jk->ij", basis(x[take]/scale), coef).max(1)
    slope, bias = np.polyfit(np.log(observed), np.log(ref/500), 1)
    exponent = 1.+weight*(slope-1.)
    gain = 500*np.exp(bias*weight)
    assert exponent > 0 and gain > 0 and np.all(coef>=0)
    raw = gain*np.einsum("ijk,jk->ij",basis(x/scale),coef)**exponent
    if timed:
        use = d.high & d.timed & ((d.other & (d.c.split=="development")) |
                                  np.isin(np.arange(len(x)),ids))
        mapping = knots(raw[use].max(1),d.ruler[use],6)
    else:
        mapping = fit_context(d,context(d,x),raw,basis)
    return scale, coef, gain, exponent, mapping, timed


def crossvalidate(d, x, exercises):
    r = d.reviewed
    out = np.zeros((len(r),6))
    coords = None if exercises is not None else context(d,x)
    fold = np.zeros(len(r),int)
    for j, (train_ix,test_ix) in enumerate(GroupKFold(5).split(r,groups=d.c.family[r])):
        learn, test = r[train_ix], r[test_ix]
        assert not set(d.c.family[learn]) & set(d.c.family[test])
        model = train(d,x,learn,exercises)
        out[test_ix] = apply(x[test],model,None if coords is None else coords[test])
        fold[test_ix] = j
    return out,fold


def export(model):
    scale, coef, gain, exponent, mapping, timed = model
    assert timed
    lines = ["#pragma once", "namespace chart_radar::v53::independent {"]
    for name, matrix in (("unit",scale),("weight",coef)):
        lines.append(f"inline constexpr double {name}[6][{matrix.shape[1]}] = {{")
        for row in matrix:
            lines.append("    {"+", ".join(format(v,".17g") for v in row)+"},")
        lines.append("};")
    for name, row in zip(("sourcePoints","displayPoints"), mapping):
        lines.append("inline constexpr double "+name+"[] = {"+", ".join(format(v,".17g") for v in row)+"};")
    lines.extend([f"inline constexpr double gain={gain:.17g}, exponent={exponent:.17g};","}",""])
    (HERE/"response.hpp").write_text("\n".join(lines))


if __name__ == "__main__":
    d = Study()
    x = d.replay(sys.argv[1])
    export(train(d, x, d.reviewed, drills(sys.argv[1])))
