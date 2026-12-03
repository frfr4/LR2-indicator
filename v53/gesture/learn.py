"""Learn independent positive scores and a common units conversion."""
import sys

import numpy as np
from scipy.optimize import minimize

from inspect_motion import HERE, Study
from exercises import drills
from calibration import knots


def basis(u):
    linear=np.minimum(u,1.)+np.log1p(np.maximum(u-1.,0.))
    return np.concatenate([np.sqrt(u),linear,2*u*u/(1.+u*u),2*(u/(1.+u))],axis=2)


def fit(d, x, ids, exercises):
    # Regularise transient and sustained pressures separately. These
    # factors become part of each fixed positive coefficient at export.
    weights = np.ones((6,80))
    weights[:5] = np.tile([.22,.42,1.,1.5,.6],16)
    weights[5,:18] = np.tile([.45,1.,1.3],6)
    penalty_units = np.tile(weights,4)
    def features(u):
        return basis(u)*penalty_units

    # The two earlier user examples are disjoint from all round-one folds.
    ids = np.r_[ids, d.examples]
    prior = np.isin(ids, d.examples)
    scale = np.maximum(.001, np.quantile(x[ids], .85, axis=0)+.2*x[ids].max(0))
    ref = np.where(np.isfinite(d.ruler[ids]), d.ruler[ids], d.c.base[ids,:8].max(1))
    z = features(x[ids]/scale)*(500/ref[:,None,None])
    primary, secondary, memo = d.p[ids], d.s[ids], d.note[ids]
    partial = memo & ~primary.any(1, keepdims=True)
    target = np.where(primary, 1., np.where(secondary, .73, np.where(memo, .72, .50)))
    importance = np.where(primary, 3., np.where(secondary, .65, np.where(memo, .7, .14)))
    margin = np.where(primary[:,None,:], -.04, .14)
    target[prior[:,None] & secondary] = .91
    importance[prior[:,None] & secondary] = 30.
    margin = np.broadcast_to(margin, (len(ids),1,6)).copy()
    margin[prior,0,:] = np.where(secondary[prior], .035, margin[prior,0,:])
    memo_margin = np.where(partial[:,None,:], -.12, .06)
    order = secondary[:,:,None] & ~(primary | secondary | memo)[:,None,:]
    penalty = 45.
    ridge = .8
    motion, tags = exercises
    dz = features(motion/scale)
    dm = np.where(tags[:,None,:], -.03, .24)
    # Same tempo and duration. Repeating two keys still requires the
    # sustained re-strike of each finger. Only rank the matching drills.
    solo, fixed = np.arange(3,len(tags),12), np.arange(4,len(tags),12)
    assert tags[solo,3].all() and tags[fixed,4].all()

    # Preserve every user's rank label. A missing HARD measurement gives
    # a weaker reference for absolute points, not a weaker classification.
    importance[~np.isfinite(d.ruler[ids])] *= .4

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
        # Synthetic contrasts supply ordering only, never a target score.
        dv = np.einsum("ijk,jk->ij", dz, u)
        lv = np.log(.04+dv)
        violation = np.maximum(0, lv[:,None,:]-lv[:,:,None]+dm)*tags[:,:,None]
        slope = (violation.sum(1)-violation.sum(2))/(.04+dv)
        order_gap = np.maximum(0, lv[solo,3]-lv[fixed,4])
        slope[solo,3] += order_gap/(.04+dv[solo,3])
        slope[fixed,4] -= order_gap/(.04+dv[fixed,4])
        cost += penalty*10*(order_gap**2).sum()
        cost += penalty*10*(violation**2).sum()
        delta += penalty*10*np.einsum("ijk,ij->jk", dz, slope)
        return cost/2, delta.ravel()

    result = minimize(objective, np.full(6*z.shape[2], 1/z.shape[2]), jac=True,
                      method="L-BFGS-B", bounds=[(0,None)]*(6*z.shape[2]),
                      options={"maxiter":3000, "ftol":2.e-7})
    if not result.success:
        raise RuntimeError(result.message)
    coef = result.x.reshape(6,-1)*penalty_units
    # Padded channels must have zero influence, including on future charts.
    coef[[1,4],:] = coef[[1,4],:]*np.tile(np.arange(80)<40,4)
    coef[5,:] *= np.tile(np.arange(80)<18,4)

    use = d.high & d.timed & ((d.other & (d.c.split=="development")) |
                              np.isin(np.arange(len(x)),ids))
    peak = raw_points(x[use],scale,coef).max(1)
    xp,yp = knots(peak,d.ruler[use],8)
    assert np.all(np.diff(yp)>0.) and coef.min()>=0
    return scale,coef,xp,yp


def raw_points(x,scale,coef):
    return 500.*np.einsum("ijk,jk->ij",basis(x/scale),coef)


def apply(x,model):
    scale,coef,xp,yp=model
    raw=raw_points(x,scale,coef)
    # Smoothly extend beyond the last reference group with positive slope.
    tail=np.maximum(0.,raw-xp[-1])
    # Below the first group a short isolated burst carries less sustained
    # burden. Use a convex toe through (0,0) and the first empirical point.
    mapped=np.where(raw<xp[1],yp[1]*(raw/xp[1])**1.18,np.interp(raw,xp,yp))
    return np.round(mapped+250.*np.log1p(tail/400.),2)


def export(model):
    scale, coef, xp, yp = model
    lines = ["#pragma once", "namespace chart_radar::v53::gesture {"]
    for name, matrix in (("unit",scale),("weight",coef)):
        lines.append(f"inline constexpr double {name}[6][{matrix.shape[1]}] = {{")
        for row in matrix:
            lines.append("    {"+", ".join(format(v,".17g") for v in row)+"},")
        lines.append("};")
    for name, row in zip(("sourcePoints","displayPoints"), (xp,yp)):
        lines.append("inline constexpr double "+name+"[] = {"+", ".join(format(v,".17g") for v in row)+"};")
    lines.extend(["}",""])
    (HERE/"curves.hpp").write_text("\n".join(lines))


if __name__ == "__main__":
    d = Study()
    x = d.replay(sys.argv[1])
    export(fit(d, x, d.reviewed, drills(sys.argv[1])))
