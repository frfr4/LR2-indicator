"""Learn increasing point conversions on training charts only."""
import numpy as np
from scipy.optimize import nnls
from sklearn.isotonic import IsotonicRegression


def knots(observed, reference, groups):
    # The median of equal-population groups limits the effect of very
    # difficult outliers. Retain a positive slope through any pooled ties.
    order = np.argsort(observed, kind="stable")
    medians = [(np.median(observed[ix]), np.median(reference[ix]))
               for ix in np.array_split(order,groups)]
    x,y = np.array(medians).T
    assert x[0] > 0. and np.all(np.diff(x)>0)
    y = IsotonicRegression().fit_transform(x,y)
    return np.r_[0.,x], np.r_[0.,.2*x+.8*y]


def convert(raw, mapping):
    x,y = mapping
    # Continue above the last observed knot. No top score or per-song ceiling.
    return np.interp(raw,x,y)+.425*np.maximum(0.,raw-x[-1])


def context(d, summary):
    # Pressure from the key-only measurement. A concurrent scratch is
    # represented by the two separate mapped and physical deck channels.
    pressure = np.expm1(d.c.motion[:,165:285]).reshape(len(d.keys),3,8,5)
    demand = pressure[:,:,:3,:].reshape(len(d.keys),-1)
    demand = np.column_stack([demand,demand**1.6])
    extra = np.broadcast_to(demand[:,None,:],(len(d.keys),6,demand.shape[1])).copy()
    extra[:,5]=0.
    return np.concatenate([summary,extra],axis=2)


def fit_context(d, x, raw, basis):
    take = d.high & ~d.timed & d.other & (d.c.split=="development")
    ref = d.ruler[take]
    peak = raw[take].max(1)
    mapping = knots(peak,ref,16)
    scale = np.maximum(.001,np.percentile(x[take],90,axis=0))
    z = basis(x[take]/scale)
    terms = []
    # A chart rating supervises a supported action more reliably than one
    # that is sporadic. This confidence weighting is confined to fitting.
    for a in range(6):
        ratio = raw[take,a]/peak
        keep = ratio>0
        w = np.sqrt(.1+ratio[keep]**6)
        y = ref[keep]*np.sqrt(ratio[keep])
        m = z[keep,a]*w[:,None]
        gram = m.T@m+np.eye(m.shape[1])
        lower = np.linalg.cholesky(gram)
        terms.append(nnls(lower.T,np.linalg.solve(lower,m.T@(w*y)))[0])
    return mapping,scale,np.array(terms)


def estimate(x, raw, model, basis):
    mapping,scale,terms = model
    values = np.empty_like(raw)
    for start in range(0,len(x),512):
        block = slice(start,start+512)
        values[block] = np.einsum("ijk,jk->ij",basis(x[block]/scale),terms)
    # The context term cannot invent a skill without measured action.
    return np.round(np.sqrt(convert(raw,mapping)*values),2)
