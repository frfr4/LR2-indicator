"""An adjustable kernel on T's hand contrasts. Every trial refits both lamps."""
from common import *
from fit_s import MODEL,BLEND
from search import design,predict,latent,stars,cho_factor,cho_solve,nnls
from dataclasses import dataclass,replace,asdict

@dataclass(frozen=True)
class Trial:
    gamma:float=.13
    ridge:float=.028
    linear:float=.75
    robust:float=.8
    auxiliary:float=.75
    popularity:float=.30
    gap_reg:float=.25
    cost_reg:float=1.
    detail:float=1.
    gesture:float=1.
    hand:float=.55
    extreme:float=.55
    sequence:float=.70
    relative:float=.70
    contrast:float=.0
    rational:float=.0

def matrix(d,j):
    z,w=design(d,j,MODEL)
    h=d['hand'][:,:,:,[1,0,2] if j else [1,5,4],:]
    avg=h.mean((1,2))
    a=np.log1p(avg)
    # Whole-to-peak or whole-to-tail contrast, and same-device placement variation.
    dispersion=(h[:,:,:,0,:].std(1)/(1.+h[:,:,:,0,:].mean(1))).mean(1)
    x=np.c_[z,a[:,1]-a[:,0],a[:,2]-a[:,0],dispersion]
    assert x.shape==(len(z),193) and np.isfinite(x).all()
    w[73:115]/=MODEL.scale;w[115:]/=MODEL.extras
    return x,np.r_[w,np.full(30,1/np.sqrt(30))]
def scale(w,s):
    return w*np.repeat([1.,s.detail,s.gesture,s.hand,s.extreme,s.sequence,s.relative,s.contrast],
                       [6,49,18,30,12,36,12,30])
def kernel(A,B,s):
    dot=A@B.T
    d2=np.einsum('ij,ij->i',A,A)[:,None]+np.einsum('ij,ij->i',B,B)[None,:]-2.*dot
    x=s.gamma*d2
    return 1.+s.linear*dot+(1.-s.rational)*np.exp(-x)+s.rational/(1.+x)
def fit(d,j,s,features,train,aux):
    z,w=features
    y=d['Y'][:,j]
    anchor=train&np.isfinite(y)
    extra=train&~anchor&np.isfinite(aux[:,0])&(s.auxiliary>0.)
    use=anchor|extra
    assert not np.isfinite(aux[~train,0]).any()
    mu=z[anchor].mean(0);sd=z[anchor].std(0)
    factor=scale(w,s)/np.where(sd>1.e-8,sd,1.)
    A=(z[use]-mu)*factor
    K=kernel(A,A,s)
    F=d['F'][j,use]
    base=(1.+1000./(d['pop'][use]+1))**s.popularity
    if extra.any():base[extra[use]]*=(1.+60./aux[extra,2])/s.auxiliary
    y0=np.where(anchor,y,aux[:,0])[use]
    target=np.c_[y0,latent(y0,d['m'])]
    def solve(G,X,t,initial,lam,robust):
        diag=initial
        rhs=np.c_[t,X];cols=t.shape[1]
        for _ in range(4):
            # Reuse one factorization for all labels and physical cost terms.
            C=G.copy(order='F');C.flat[::len(G)+1]+=lam*diag
            cf=cho_factor(C,overwrite_a=True,check_finite=False)
            tmp=cho_solve(cf,rhs,check_finite=False)
            yt=tmp[:,:cols];xt=tmp[:,cols:]
            root=np.linalg.cholesky(X.T@xt+s.cost_reg*np.eye(X.shape[1]))
            price=np.array([nnls(root.T,np.linalg.solve(root,v))[0] for v in (X.T@yt).T]).T
            alpha=yt-xt@price
            residual=lam*diag*alpha[:,0]
            diag=initial*np.hypot(1.,residual/robust)
        return alpha,price
    alpha,cost=solve(K,F,target,base,s.ridge,(1.+j)*s.robust)
    if not j:
        both=anchor[use]&np.isfinite(d['Y'][use,1])
        gap=d['Y'][use,1][both]-y0[both]
        assert np.all(gap>=0)
        coef,price=solve(K[np.ix_(both,both)],-np.arcsinh(F[both]),np.log(gap+.05)[:,None],
                         base[both],s.gap_reg,.5)
        third=np.zeros(len(alpha));third[both]=coef[:,0]
        alpha=np.c_[alpha,third];cost=np.c_[cost,price]
    assert np.all(cost>=0.) and np.isfinite(alpha).all()
    return mu,factor,A,alpha,cost
def infer(z,F,model,s):
    mu,factor,A,alpha,cost=model
    raw=kernel((z-mu)*factor,A,s)@alpha
    x=raw+F@cost
    if x.shape[1]==3:x[:,2]=np.exp(raw[:,2]-np.arcsinh(F)@cost[:,2])
    return np.c_[x[:,:2],raw[:,:2],x[:,2:]]
def cross(d,X,s,repeat):
    valid=d['dev']&np.isfinite(d['Y'][:,0])
    assert not np.any(d['dev']&np.isfinite(d['Y'][:,1])&~valid)
    pred=[np.full((len(valid),k),np.nan) for k in [5,4]]
    g=folds(d,repeat)
    for fold in range(5):
        tr=d['dev']&(g!=fold)
        val=valid&(g==fold)
        assert not set(d['family'][tr])&set(d['family'][val])
        with np.load(auxpath(repeat,fold)) as a:
            if repeat:assert np.array_equal(g,a['fold'])
            for j,name in enumerate(['easy','hard']):
                fitted=fit(d,j,s,X[j],tr,a[name])
                pred[j][val]=infer(X[j][0][val],d['F'][j,val],fitted,s)
    assert all(np.isfinite(v[valid]).all() for v in pred)
    return [v[valid] for v in pred]
def init(d):
    # Discard evaluation targets before search, even when reusing a development cache.
    d['Y'][~d['dev']]=np.nan
    return [matrix(d,j) for j in (0,1)]
