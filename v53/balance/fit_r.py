"""Fit monotone gauge costs plus neutral effort. Run from the private replay directory."""
import csv,sys,gzip
from pathlib import Path
import numpy as np
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import nnls
HERE=Path(__file__).resolve().parent
Q=HERE.parent/'tempo'
OUT=HERE/'results'
sys.path.insert(0,str(Q))
from fit_gauge import inputs as original_inputs,features,contrasts,latent,stars,emit,kernel
def inputs():
    data=original_inputs()
    _,md,_,_,_,_,_,L,rich,timed=data
    # Q stored the original decoder's four unaffected actions. Whenever
    # headerSlope*Risk is zero they are also the exact neutral readings.
    # Reconstruct only charged actions or the two changed rate integrals.
    with gzip.open(Q/'results/charts-v53q.tsv.gz','rt') as f:
        rows=[s.split() for s in f]
    assert [r[0] for r in rows]==list(md)
    use=timed&((L[:,34]>=240)|(L[:,34]<=0))
    for j,col in [(1,1),(2,2),(3,3),(6,7)]:
        rich[use,j]=np.array([float(s[col]) for s in rows])[use]
    return data
def traces(md,timed):
    lines=[s.split() for s in Path('rtrace.tsv').read_text().splitlines()]
    assert [r[0] for r in lines]==list(md[timed])
    t=np.array([r[1:] for r in lines],float)
    assert t.shape==(2835,52) and np.isfinite(t).all() and t.min()>=0.
    return t
def expanded(B,trace):
    C=contrasts(B)
    u=np.log1p(trace[:,16:])
    # EASY: all suffixes, ending first and fourth moments. HARD: full
    # path first/fourth moments and largest onset under remaining hand load.
    return [np.c_[C,u[:,12:30]],np.c_[C,u[:,:12],u[:,30:]]]
def design(z,j):
    gain=np.ones(z.shape[1])
    gain[4:6]=1.4
    if z.shape[1]==73:
        gain[12:14]=1.4
        if j==0:gain[45:55]=1.5
    return gain
def solve(z,f,j,pop,y,train,m,gamma=.09,ridge=.014,robust=True,paired=None):
    use=train&np.isfinite(y)
    mu=z[use].mean(0);sigma=z[use].std(0)
    scale=design(z,j)/(np.sqrt(z.shape[1])*np.where(sigma>1.e-8,sigma,1.))
    A=(z[use]-mu)*scale
    gram=kernel(A,A,gamma,.75)
    base=(1.+1000./(pop[use]+1))**.30
    diag=base
    target=np.c_[y[use],latent(y[use],m)]
    F=f[use]
    # Reweight residuals only while fitting. No cap on a prediction.
    for _ in range(4 if robust else 1):
        chol=cho_factor(gram+np.diag(ridge*diag))
        y0=cho_solve(chol,target)
        f0=cho_solve(chol,F)
        G=F.T@f0;h=F.T@y0
        root=np.linalg.cholesky(G+np.eye(G.shape[0]))
        cost=np.array([nnls(root.T,np.linalg.solve(root,v))[0] for v in h.T]).T
        alpha=y0-f0@cost
        error=target-gram@alpha-F@cost
        diag=base*np.hypot(1.,error[:,0]/(1.+j))
    # A third response estimates the relative advantage of recovery. Share
    # the EASY kernel. The ten charts without HARD are absent from this loss.
    if paired is not None:
        both=np.isfinite(paired[use])
        gap=paired[use][both]-y[use][both]
        assert np.all(gap>=0.)
        target=np.log(gap+.05)
        # Multiplicative advantage uses the signed proportional change
        # exp(asinh(x)) = x + hypot(1,x), linear for large surpluses.
        K=gram[both][:,both];G=np.arcsinh(F[both]);diag=base[both]
        for _ in range(4):
            chol=cho_factor(K+np.diag(.25*diag))
            yt=cho_solve(chol,target);ft=cho_solve(chol,G)
            root=np.linalg.cholesky(G.T@ft+np.eye(G.shape[1]))
            price=nnls(root.T,np.linalg.solve(root,-G.T@yt))[0]
            coef=yt+ft@price
            diag=base[both]*np.hypot(1.,(target-K@coef+G@price)/.5)
        third=np.zeros(len(alpha));third[both]=coef
        alpha=np.c_[alpha,third];cost=np.c_[cost,price]
    assert (cost>=0.).all()
    return mu,scale,A,alpha,cost
def run(z,f,model,m,j,gamma=.09):
    mu,scale,A,alpha,cost=model
    raw=kernel((z-mu)*scale,A,gamma,.75)@alpha
    def stars_mix(x):
        fraction=(.65,.50)[j]
        return (1.-fraction)*x[:,0]+fraction*stars(x[:,1],m)
    # The nonnegative price lowers the predicted advantage when recovery falls.
    gap=np.exp(raw[:,2]-np.arcsinh(f)@cost[:,2]) if raw.shape[1]==3 else None
    return stars_mix(raw+f@cost),stars_mix(raw),gap
def write_model(dst,name,model):
    mu,scale,A,alpha,cost=model
    # Quantize archived centres only. Keep inputs and weights in double.
    A=np.array([[float(format(v,'.9g')) for v in r] for r in A])
    dst.write('namespace '+name+' {\n')
    for key,values in [('mean',mu),('scale',scale),('alpha',alpha),('cost',cost)]:
        emit(dst,key,values)
    dst.write('inline constexpr double center[][73]={\n')
    for row in A:dst.write('{'+','.join(format(v,'.9g') for v in row)+'},\n')
    dst.write('};\n}\n')
    return mu,scale,A,alpha,cost
def stats(estimate,truth):
    out=[]
    for a in [*abs(estimate-truth).T,abs(np.diff(estimate,axis=1)-np.diff(truth,axis=1)).ravel()]:
        t=a[np.isfinite(a)]
        out.extend([len(t),*np.round([np.mean(t),np.median(t),np.quantile(t,.9),np.sqrt(np.mean(t*t))],5)])
    return out
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    B,summary,F=features(L,rich)
    Z=expanded(B[timed],traces(md,timed))
    yy=Y[timed];dev=train[timed];group=fold[timed]
    pred=np.zeros_like(Y);neutral=np.zeros_like(Y);gap=np.zeros(len(md))
    with (HERE/'weights_r.hpp').open('w') as dst:
        dst.write('#pragma once\n// Generated with balance/fit_r.py. Only numerical chart features and weights.\nnamespace chart_radar::v53::conversion::weights {\n')
        emit(dst,'ruler',m)
        for j,name in enumerate(('easy','hard')):
            model=solve(Z[j],F[j][timed],j,pop[timed],yy[:,j],dev,m,paired=yy[:,1] if not j else None)
            model=write_model(dst,name,model)
            pred[timed,j],neutral[timed,j],adv=run(Z[j],F[j][timed],model,m,j)
            if not j:gap[timed]=adv
            # No end clock on summary-only records. Withhold its cost at
            # training AND replay. These outputs are replaced on local decode.
            costs=F[j].copy()
            if not j:costs[:,1]=0.
            compact=solve(summary,costs,j,pop,Y[:,j],train,m,paired=Y[:,1] if not j else None)
            pred[~timed,j],neutral[~timed,j],adv=run(summary[~timed],costs[~timed],compact,m,j)
            if not j:gap[~timed]=adv
        dst.write('}\n')
    pred[:,0]=.5*(pred[:,0]+neutral[:,1]-gap)
    pred[L[:,34]<50,0]=-1.
    assert np.isfinite(pred).all()
    with open('rfit.tsv','w') as f:
        for k,a,b in zip(md,pred,neutral):print(k,*a,*b,sep='\t',file=f)
    print('Outside',stats(pred[~train],Y[~train]))
    if '--folds' not in sys.argv:return
    with (OUT/'gauge_folds.tsv').open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(['model','gamma','ridge',*[g+'_'+s for g in ('easy','hard','gap') for s in ('n','mae','median','p90','rms')]])
        for tag,zz,gamma,ridge,robust in [
               ('neutral',[contrasts(B[timed]),B[timed]],.09,.014,True),
               ('trace_ls',Z,.09,.014,False),('trace_wide',Z,.18,.04,True),
               ('independent',Z,.09,.014,True),('R',Z,.09,.014,True),('no_clock',[summary[timed]]*2,.09,.014,True)]:
            v=np.full_like(yy,np.nan)
            for k in range(5):
                tr=dev&(group!=k);te=dev&(group==k)
                assert not set(c.family[timed][tr])&set(c.family[timed][te])
                for j in range(2):
                    f0=F[j][timed].copy()
                    if tag=='no_clock' and not j:f0[:,1]=0.
                    model=solve(zz[j],f0,j,pop[timed],yy[:,j],tr,m,gamma,ridge,robust,
                                yy[:,1] if not j and tag in ("R","no_clock") else None)
                    v[te,j],neutral_y,adv=run(zz[j][te],f0[te],model,m,j,gamma)
                    if not j:advantage=adv
                if advantage is not None:v[te,0]=.5*(v[te,0]+neutral_y-advantage)
            w.writerow([tag,gamma,ridge,*stats(v[dev],yy[dev])]);f.flush()
if __name__=='__main__':main()
