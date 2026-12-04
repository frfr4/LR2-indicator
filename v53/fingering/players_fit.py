"""Fit player abilities to development anchors and estimate auxiliary training targets.
Raw observations, per-person strengths and fitted labels stay in the scratch directory.
"""
from training import load,latent,stars,write,np,Path
from paired import load as observations
from player_check import official_entries
from scipy.special import expit

def joined(d):
    md=d['md'];index={k:i for i,k in enumerate(md)}
    keys,user,item,lamp=observations('observations.zip')
    pos=np.array([index.get(k,-1) for k in keys],np.int32)[item]
    take=pos>=0
    return user[take],pos[take],lamp[take]
def ability(u,i,passed,slope,b,anchors):
    tr=anchors[i]
    users,items,labels=u[tr],i[tr],passed[tr]
    count=np.bincount(users,minlength=73920);strength=np.zeros(len(count))
    a=slope[items];offset=a*b[items]
    for _ in range(8):
        grad=-.7*strength;info=np.full_like(grad,.7)
        for start in range(0,len(users),250000):
            sl=slice(start,start+250000);ui=users[sl];ai=a[sl]
            p=expit(ai*strength[ui]-offset[sl])
            grad+=np.bincount(ui,weights=ai*(labels[sl]-p),minlength=len(count))
            info+=np.bincount(ui,weights=ai*ai*p*(1-p),minlength=len(count))
        strength+=np.clip(grad/info,-1.,1.)  # Newton step in player estimation
    return strength,count
def borrowed(d,u,i,passed,who,x,counts):
    # Fit a logistic response by chart, allowing slope variation about
    # the training population. Use only records linked to other anchors.
    keep=who[i]&(counts[u]>=8)
    theta=x[u[keep]];col=i[keep];y=passed[keep]
    N=len(who)
    sums=lambda w:np.bincount(col,weights=w,minlength=N)
    n=sums(None);ok=sums(y)
    center=sums(theta)/(n+(n==0));t=theta-center[col]
    slope=np.full(N,3.0)
    intercept=np.log((ok+1.)/(n-ok+1.))
    for _ in range(40):
        prob=expit(intercept[col]+slope[col]*t);h=prob*(1.-prob)
        g0=sums(y-prob)-.15*intercept
        g1=sums((y-prob)*t)-4.*(slope-3.)
        h0=sums(h)+.15;h1=sums(h*t);h2=sums(h*t*t)+4.
        det=h0*h2-h1*h1
        di=(g0*h2-g1*h1)/det;ds=(g1*h0-g0*h1)/det
        step=np.hypot(di,ds)
        if np.max(step)<1e-7:break
        # Damped Newton step, leaving both fitted parameters unbounded.
        alpha=1./np.maximum(1.,step/.65)
        intercept+=alpha*di;slope+=alpha*ds
    else:raise ValueError('player model did not converge')
    good=who&(n>=60)&(np.minimum(ok,n-ok)>=6)&(slope>1.)
    # Precision of a translated logistic curve at fixed player strength.
    b=center-intercept/np.where(good,slope,1.)
    return np.where(good,stars(b,d['m']),np.nan),n,ok,slope,sums(h)*slope**2

def main():
    d=load();u,i,v=joined(d);md=d['md'];Y=d['Y'];dev=d['dev'];fold=d['fold']
    ref=official_entries(Path('entries.json'))
    discr=np.array([ref[k]['chartDiscrimination'] if k in ref else 0. for k in md])
    rows=[]
    for f in [-1,0,1,2,3,4]:
        use=dev&(fold!=f)
        assert not set(d['family'][use])&set(d['family'][~use])
        agg={}
        for j,lamp in enumerate(['easy','hard']):
            b=np.array([ref[k]['clearDifficulty'][lamp] if np.isfinite(Y[a,j]) else 0. for a,k in enumerate(md)])
            train=use&np.isfinite(Y[:,j]);passed=v>=(2+2*j)
            strength,counts=ability(u,i,passed,discr,b,train)
            # Hold reference targets out of the auxiliary fit. Evaluate its
            # noise separately on inner held-out development families.
            who=(use&~np.isfinite(Y[:,j]))|(dev&(fold==f)&np.isfinite(Y[:,j]))
            pred,n,ok,slope,info=borrowed(d,u,i,passed,who,strength,counts)
            other=dev&(fold==f)&np.isfinite(Y[:,j])&np.isfinite(pred)
            extra=use&~np.isfinite(Y[:,j])&np.isfinite(pred)
            err=abs(pred[other]-Y[other,j])
            rows.append([f,lamp,train.sum(),int(train[i].sum()),sum(counts>=8),extra.sum(),
                int(n[extra].sum()),len(err),round(err.mean(),5) if len(err) else 'NA',
                round(np.median(err),5) if len(err) else 'NA'])
            agg[lamp]=np.c_[np.where(extra,pred,np.nan),n,info,slope]
            if f==-1:np.savez('s_skill_'+lamp+'.npz',x=strength,count=counts,a=discr,b=b)
        np.savez('s_aux_'+str(f)+'.npz',**agg)
        print(rows[-2:],flush=True)
    write('auxiliary.tsv',['fold','lamp','anchors','anchor_records','players_ge8','unrated_used',
          'unrated_records','inner_check_n','inner_MAE','inner_median'],rows)
if __name__=='__main__':main()
