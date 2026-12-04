"""다섯 축의 비음수 가격을 원곡 가중 강건 손실로 적합한다."""
from collections import Counter
import numpy as np
from scipy.optimize import nnls
from scipy.stats import qmc

from data import AXES

SCALE=38.
PROPOSALS=qmc.Sobol(7,scramble=True,seed=470312).random_base2(9)


def config(i):
    a,b,c,d,e,f,g=PROPOSALS[i]
    return dict(power=.65+.70*a,positive=10**(-.7+1.5*b),mention=10**(-1.2+1.3*c),
                pair=10**(-.8+1.5*d),ridge=10**(-2.15+1.9*e),margin=15.+35.*f,strong=.70+.18*g)


def weights(f):
    count=Counter(f)
    w=np.array([1./count[k] for k in f])
    return w/w.sum()


def ruler(d,train):
    h=d['hard']
    keep=train&np.isfinite(h)&(h>=3)&(h<=26)
    y=d['base'][keep].max(1)
    X=np.column_stack((np.ones(len(y)),h[keep]))
    w0=weights(d['family'][keep])
    w=w0.copy()
    for _ in range(48):
        scale=np.sqrt(w)
        coef=np.linalg.lstsq(X*scale[:,None],y*scale,rcond=None)[0]
        w=w0/np.hypot(1.,(X@coef-y)/SCALE)
    if coef[1]<=0.:raise ValueError('양의 눈금 식별 불가')
    return coef


def estimate(d,train,p):
    coeff=ruler(d,train)
    known=train&np.isfinite(d['hard'])
    calibrated=coeff[0]+coeff[1]*d['hard']
    peak=d['base'].max(1)
    magnitude=np.where(np.isfinite(calibrated),calibrated,peak)
    design=d['work']**p['power']
    pairs=d['pair']**p['power']
    models=[]
    for ax in range(5):
        full=np.column_stack((d['base'][:,ax],design[:,ax]))
        norms=np.sqrt(np.average(full[train]**2,axis=0,weights=weights(d['family'][train])))
        norms[norms==0]=1.
        norm=full/norms
        prior=np.array([norms[0],0.,0.,0.])
        # All HARD-labelled charts inform every axis' common absolute scale.
        # No chart is selected by the S winner. The relative S profile here
        # is a prior, not an observed axis target.
        mats=[norm[known]]
        targets=[np.divide(magnitude[known]*d['base'][known,ax],peak[known],out=np.zeros(sum(known)),where=peak[known]!=0)]
        wts=[weights(d['family'][known])]
        kinds=[np.zeros(sum(known),bool)]
        for lower,strong,mass in [(1,p['strong'],p['mention']),(2,.90,p['positive']),(3,1.,p['positive'])]:
            take=train&(d['label'][:,ax]==lower)
            if not take.any():continue
            mats.append(norm[take]); targets.append(strong*magnitude[take])
            wts.append(mass*weights(d['family'][take]));kinds.append(np.ones(sum(take),bool))
        # Counterfactual excerpts train physical additions with the same prior
        # scalar on both sides, never a fabricated absolute chart difficulty.
        take=train&np.isfinite(pairs[:,ax,0,0])
        gap=(pairs[take,ax,0]-pairs[take,ax,1])/norms[1:]
        mats.append(np.column_stack((np.zeros(len(gap)),gap)))
        targets.append(np.full(len(gap),p['margin']));wts.append(p['pair']*weights(d['family'][take]));kinds.append(np.ones(len(gap),bool))
        X=np.concatenate(mats); y=np.concatenate(targets); group=np.concatenate(wts); lower=np.concatenate(kinds)
        beta=prior.copy()
        ridge=p['ridge']
        # Fixed 12 majorization steps, each a 4-variable strictly convex NNLS
        # update. Satisfied one-sided conditions have zero target displacement.
        for _ in range(12):
            pred=X@beta
            residual=np.where(lower,np.minimum(0.,pred-y),pred-y)
            w=group/np.hypot(1.,residual/SCALE)
            gram=X.T@(w[:,None]*X)+np.eye(4)*ridge
            rhs=X.T@(w*(pred-residual))+ridge*prior
            chol=np.linalg.cholesky(gram)
            beta=nnls(chol.T,np.linalg.solve(chol,rhs))[0]
        models.append((beta/norms).tolist())
    return dict(coef=models,ruler=coeff.tolist(),power=p['power'])


def predict(d,model):
    c=np.asarray(model['coef'])
    z=d['base'].copy()
    z[:,:5]=z[:,:5]*c[:,0]+np.sum(d['work']**model['power']*c[:,1:],axis=-1)
    return z


def metric(d,mask,model,z):
    known=mask&np.isfinite(d['hard'])
    target=np.array(model['ruler'])[0]+model['ruler'][1]*d['hard'][known]
    def avg(v,f):return float(np.average(v,weights=weights(f))) if len(v) else 0.
    abs_error=avg(abs(z[known].max(1)-target),d['family'][known])
    six=z[:,[0,1,2,3,4,6]].max(1)
    short=[]
    for types,fraction in [([2,3],.9),([1],.8)]:
        pattern=np.isin(d['label'][:,:5],types)&mask[:,None]
        row,axis=np.where(pattern)
        v=np.maximum(0.,fraction*six[row]-z[row,axis])
        short.append(avg(v,d['family'][row]))
    have=mask&np.isfinite(d['pair'][:,0,0,0])
    diff=np.diff(d['pair'][have]**model['power'],axis=2)[:,:,0,:]*-1
    gap=np.sum(diff*np.asarray(model['coef'])[:,None,1:].reshape(1,5,3),axis=2)
    physical=avg(np.maximum(0.,25.-gap).mean(1),d['family'][have])
    parts=[abs_error,*short,physical]
    return float(np.dot(parts,[1.,.20,.10,.20])),parts
