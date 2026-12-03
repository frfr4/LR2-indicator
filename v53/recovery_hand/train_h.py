"""Fit independent, nonnegative action scores. Comparisons exist only in training."""
import sys
import numpy as np
from scipy.optimize import minimize

from baseline import HERE, Study
from timeline import replay
from practice import drills, more


def practice(exe):
    a, b = drills(exe), more(exe)
    return tuple(np.concatenate(pair) for pair in zip(a, b))


def motor(x):
    # Weak positive responses retain rare physical actions, including when
    # there are few examples of that fingering in the training fold.
    def act(v, b):
        return np.log1p(v/b)

    a = x[:,1,:]
    v = np.zeros((len(x),6))
    v[:,0] = .06*act(x[:,0,88],15.)
    v[:,1] = (.115*act(a[:,160],16.) + .065*act(a[:,161],40.)
              + .08*act(a[:,162],8.) + .22*act(a[:,163],4.))
    v[:,2] = .23*act(x[:,2,3],10.) + .055*act(x[:,2,108],7.)
    v[:,3] = .13*act(x[:,3,88],4.) + .055*act(x[:,3,93],6.)
    v[:,3] += .055*act(x[:,3,163],13.)
    v[:,4] = .055*act(x[:,4,93],12.) + .58*np.log1p((x[:,4,183]/78.)**2)
    v[:,5] = .022*x[:,5,2] + .031*x[:,5,5] + .11*act(x[:,5,17],.6)
    v[:,5] += .065*act(x[:,5,83],8.) + .065*act(x[:,5,93],2.) + .052*act(x[:,5,108],12.)
    # A single finger or an intact grip sustaining fast re-strikes accumulates
    # an extra dose. Both features are measured inside that same action.
    v[:,3] += .12*np.log1p((x[:,3,6]/60.)**4)
    v[:,4] += .12*np.log1p((x[:,4,31]/25.)**4)
    return .62*v


def basis(u):
    return np.concatenate([u/(1.+u)*2, 2*u*u/(1.+u*u)], axis=2)


def regularization():
    # Relative shrinkage for short, medium, long, accumulated and concurrent
    # observations. The final bank contains two explicit motor terms only.
    row = np.tile([.22,.42,1.,1.5,.6],8)
    w = np.zeros((6,200))
    w[:5,:40] = row
    w[[0,2,3],40:80] = row
    w[5,:18] = np.tile([.45,1.,1.3],6)
    w[:,80:120] = row*np.array([.10,0.,.12,.01,.01,.07])[:,None]
    w[:,120:160] = row*np.array([.04,0.,.06,.45,.5,0.])[:,None]*.5
    return np.tile(w,2)


def raw(x, unit, coef):
    return 500.*(np.einsum("ijk,jk->ij",basis(x/unit),coef)+motor(x))


def calibrate(p, ref):
    # Align the distributions on the training families. Retain a positive
    # slope even when neighbouring groups share the same reference value.
    q = [.07,.25,.55,.78,.95]
    knots = np.quantile(p,q)
    empirical = np.quantile(ref,q)
    xp = np.r_[0.,110.,knots]
    yp = np.r_[0.,99.,.45*knots+.55*empirical]
    assert np.all(np.diff(xp)>0.) and np.all(np.diff(yp)>0.)
    return xp, yp


def apply(x, model):
    unit, coef, xp, yp = model
    value = raw(x,unit,coef)
    tail = np.maximum(0.,value-xp[-1])
    return np.round(np.interp(value,xp,yp)+190.*np.log1p(tail/260.),2)


def fit(d, xx, train, exercises, exclude=()):
    z, t = exercises
    ids = np.r_[train,d.examples]
    other = d.high & d.timed & d.other & (d.c.split=="development")
    use = np.flatnonzero((other | (d.high & np.isin(np.arange(len(xx)),ids)))
                         & ~np.isin(d.c.family,exclude))
    assert not set(d.c.family[ids]) & set(exclude)
    prior = np.isin(ids,d.examples)
    weights = regularization()
    unit = np.maximum(.001,np.quantile(xx[ids],.85,axis=0)+.2*xx[ids].max(0))

    def features(v):
        return basis(v/unit)*weights

    ref = np.where(np.isfinite(d.ruler[ids]),d.ruler[ids],d.c.base[ids,:8].max(1))
    X = features(xx[ids])/(ref[:,None,None]/500.)
    V, Z = features(xx[use]), features(z)
    y = d.ruler[use]/500.
    p, s, n = d.p[ids], d.s[ids], d.note[ids]
    target = np.where(p,1.,np.where(s,.73,np.where(n,.72,.50)))
    importance = np.where(p,3.,np.where(s,.65,np.where(n,.7,.18)))
    importance[~np.isfinite(d.ruler[ids])] *= .4
    target[prior[:,None]&s] = .91
    importance[prior[:,None]&s] = 50.
    # Equal treatment of every annotated primary on a composite. Unlabelled
    # rows never become negative examples or acquire a synthetic winner.
    margin = np.where(p[:,None,:],-.04,.21)
    margin[prior,0,:] = np.where(s[prior],.035,margin[prior,0,:])
    order = np.where(prior[:,None,None],5.,np.where(p[:,None,:],4.,1.))*p[:,:,None]
    partial = n & ~p.any(1,keepdims=True)
    sup = s[:,:,None] & ~(p|s|n)[:,None,:]
    order += .1*sup+.5*partial[:,:,None]
    margin = np.where(sup,.025,np.where(partial[:,:,None],np.where(partial[:,None,:],-.12,.06),margin))
    dm = np.where(t[:,None,:],-.03,.24)
    solo = np.arange(3,48,12)
    fixed = solo+1
    assert t.shape==(80,6) and t[solo,3].all() and t[fixed,4].all()
    drill_weight = np.ones((len(t),1,1))
    drill_weight[48:] = np.tile([.4,.4,.3,.3,.1,0.,.1,.1],4)[:,None,None]
    C = motor(xx[ids])/(ref[:,None]/500.)
    D, E = motor(z), motor(xx[use])
    X,V,Z = [np.ascontiguousarray(k.transpose(1,0,2)) for k in [X,V,Z]]

    def mul(x,u):
        return (x@u[:,:,None])[:,:,0].T

    def back(x,grad):
        return (grad.T[:,None,:]@x)[:,0,:]

    def objective(flat):
        u = flat.reshape(6,-1)
        val = mul(X,u)+C
        v = np.log(val+.04)
        err = v-np.log(target+.04)
        gap = np.maximum(0.,v[:,None,:]-v[:,:,None]+margin)
        # Pseudo-Huber keeps every rank judgement, with bounded slope when
        # one gesture is ambiguous across layouts.
        robust = np.sqrt(1.+(gap/.08)**2)
        slope = gap*order/robust
        grad = (importance*err+170.*(slope.sum(1)-slope.sum(2)))/(val+.04)
        loss = (importance*err**2).sum()+170.*2*.08**2*(order*(robust-1.)).sum()+(u**2).sum()
        delta = back(X,grad)+u
        # A smooth L12 peak for the training loss only. Never applied to the
        # display values. The extra 84 charts have no user class labels.
        full = mul(V,u)+E
        peak = np.maximum(1.e-8,(full**12.).sum(1))**(1/12.)
        miss = peak-y
        loss += 70.*np.sum(miss**2)
        delta += 70.*back(V,(full/peak[:,None])**11.*miss[:,None])
        dv = mul(Z,u)+D
        lv = np.log(.04+dv)
        violation = np.maximum(0.,lv[:,None,:]-lv[:,:,None]+dm)*t[:,:,None]
        grad = (drill_weight*violation).sum(1)-(drill_weight*violation).sum(2)
        gap = np.maximum(0.,lv[solo,3]-lv[fixed,4])
        grad[solo,3] += gap
        grad[fixed,4] -= gap
        loss += 340.*((drill_weight*violation**2).sum()+(gap**2).sum())
        delta += 340.*back(Z,grad/(.04+dv))
        return loss/2,delta.ravel()

    width = X.shape[2]
    result = minimize(objective,np.full(6*width,1./width),jac=True,method="L-BFGS-B",
                      bounds=[(0,None)]*(6*width),options={"maxiter":1800,"ftol":1.e-6})
    if not result.success:
        raise RuntimeError(result.message)
    coef = result.x.reshape(6,-1)*weights
    assert np.isfinite(coef).all() and coef.min()>=0
    return unit,coef,*calibrate(raw(xx[use],unit,coef).max(1),d.ruler[use])


def export(model):
    unit, coef, xp, yp = model
    lines = ["#pragma once","namespace chart_radar::v53::fingers {"]
    for name,matrix in (("unit",unit),("weight",coef)):
        lines.append(f"inline constexpr double {name}[6][{matrix.shape[1]}] = {{")
        for row in matrix:
            lines.append("    {"+", ".join(format(v,".17g") for v in row)+"},")
        lines.append("};")
    for name,row in (("sourcePoints",xp),("displayPoints",yp)):
        lines.append("inline constexpr double "+name+"[] = {"+", ".join(format(v,".17g") for v in row)+"};")
    lines.extend(["}",""])
    (HERE/"model_h.hpp").write_text("\n".join(lines))


if __name__=="__main__":
    d = Study()
    export(fit(d,replay(d,sys.argv[1]),d.reviewed,practice(sys.argv[1])))
