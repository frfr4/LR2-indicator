"""Fit independent action costs to the same 808 development rows as P."""
from fit_r import HERE,Q,OUT,inputs,traces,emit
import sys,gzip
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0,str(Q.parent/'cadence'))
from prepare_p import development_set
from baseline_o import inputs as radar_inputs,reference

def parent():
    with gzip.open(Q/'results/charts-v53q.tsv.gz','rt') as f:
        return [s.split() for s in f]
def evidence(trace,L):
    p=trace[:,:8].copy();w=trace[:,8:16].copy()
    p[:,7]=L[:,261];w[:,7]=L[:,262] # SOF-LAN carry and total in detailOrder
    return p,w
def fit(x,p,w,dev,target,prior_row=(.96,.01,.02,.01),slope=.02,mix=.75):
    centre=np.median(x[dev].max(1))
    power=np.stack([p**1.4,w**.65],axis=2)
    strong=dev[:,None]&(x>=.8*x.max(1)[:,None])
    scale=np.stack([np.nanmedian(x[strong[:,j],j,None]/np.where(power[strong[:,j],j]>0,power[strong[:,j],j],np.nan),axis=0) for j in range(8)])
    f=np.concatenate([x[:,:,None],(x*np.log1p(x/centre))[:,:,None],np.sqrt(x[:,:,None]*power*scale)],axis=2)
    # Uneven timing is observable even when the older TECH detector is silent.
    f[:,1,3]=power[:,1,1]*scale[1,1]
    f[:,3:5,2:]=0.
    prior=np.tile(prior_row,(7,1));prior[3]=[1.-.84*slope,slope,0.,0.]
    indices=np.array([0,1,2,3,3,4,5,6])
    weight=1000.*np.array([1.,1.,6.,8.])
    t=target[dev];d=f[dev];rows=np.arange(len(t))
    def objective(v):
        beta=v.reshape(7,4)
        pred=(d*beta[indices]).sum(2)
        j=pred.argmax(1)
        error=pred[rows,j]-t
        r=np.hypot(1.,error/45.)
        val=np.sum((r-1.)*500./t)
        grad=np.zeros_like(beta)
        np.add.at(grad,indices[j],d[rows,j]*(500.*error/(t*45.**2*r))[:,None])
        delta=beta-prior
        return val+np.sum(weight*delta**2),(grad+2.*weight*delta).ravel()
    bounds=[(.3,None),(0,None),(0,None),(0,None)]*7
    bounds[12:16]=[(v,v) for v in prior[3]]
    fit=minimize(objective,prior.ravel(),method='L-BFGS-B',jac=True,
                 bounds=bounds,options=dict(maxls=80,ftol=1.e-13))
    if not fit.success:raise ValueError(fit.message)
    coeff=fit.x.reshape(7,4)[indices]
    # The two returns already pay for action rate inside the integral.
    # A shared, strictly increasing ruler preserves close grip/rehit order.
    assert np.array_equal(coeff[3],prior[3])
    # Retain one part of the prior ruler to three parts of the revised price.
    coeff=mix*coeff+(1.-mix)*np.array([1.,0.,0.,0.])
    return centre,scale,coeff
def transform(x,p,w,centre,scale,coeff):
    rate=np.sqrt(x*p**1.4*scale[:,0])
    amount=np.sqrt(x*w**.65*scale[:,1])
    amount[:,1]=w[:,1]**.65*scale[1,1]
    return x*(coeff[:,0]+coeff[:,1]*np.log1p(x/centre))+coeff[:,2]*rate+coeff[:,3]*amount
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    d,_,ids,_,_,_=radar_inputs()
    assert list(md)==d.keys and np.array_equal(ids,np.flatnonzero(timed))
    dev=development_set(d)[ids]
    assert dev.sum()==808
    p,w=evidence(traces(md,timed),L[timed])
    x=np.array([s[1:9] for s in parent()],float)[ids]
    centre,scale,coeff=fit(x,p,w,dev,reference(d.hard[ids]))
    with (HERE/'axis_weights.hpp').open('w') as f:
        f.write('#pragma once\n// Generated with balance/axis_r.py\nnamespace chart_radar::v53::balance {\n')
        f.write('inline constexpr double centre='+format(centre,'.17g')+';\n')
        emit(f,'units',scale);emit(f,'coeff',coeff)
        f.write('}\n')
    print(centre,coeff)
if __name__=='__main__':main()
