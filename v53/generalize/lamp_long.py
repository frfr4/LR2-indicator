"""Cross-fitted residuals of the ability model on the same six orders, two devices."""
from longrun import *
import joint
from scipy.linalg import solve
from functools import lru_cache

def features(d):
    # Ten actions. All moment comparisons use the same chart's fourth moment.
    h=d['hand'];avg=np.log1p(h.mean((1,2)))
    same=h[:,:,:,1]
    orders=np.log1p(same.mean(2))
    device=np.log1p(same.mean(1))
    return np.stack([avg[:,1],avg[:,0]-avg[:,1],avg[:,2]-avg[:,1],avg[:,3]-avg[:,1],
        avg[:,4]-avg[:,1],avg[:,5]-avg[:,1],orders.std(1),orders[:,0]-orders.mean(1),
        abs(device[:,0]-device[:,1]),np.ptp(orders,axis=1)],axis=1)
def proposal(rng,n,k,best):
    fresh=dict(mask=int(rng.integers(1,1024)),motion=int(rng.integers(1,1024)),
        reg=10**rng.uniform(1.3,4.6),gap_reg=10**rng.uniform(1.3,4.6),
        robust=10**rng.uniform(-.95,.55),pop=rng.uniform(-.1,.7),intercept=10**rng.uniform(.5,4.),
        spread=rng.uniform(-.6,1.))
    if not best or k==2:return fresh
    p=best[0 if k==0 else int(rng.integers(len(best)))]['params']
    for key in ('mask','motion'):
        value=p[key]
        if rng.random()<.6:value^=1<<int(rng.integers(10))
        if value:fresh[key]=value
    for key in ('reg','gap_reg','robust','intercept'):
        fresh[key]=np.exp(.81*np.log(p[key])+.19*np.log(fresh[key]))
    for key in ('pop','spread'):fresh[key]=.82*p[key]+.18*fresh[key]
    return fresh

def selected(p):
    return np.array([10*i+j for i in range(10) if p['mask']&(1<<i) for j in range(10) if p['motion']&(1<<j)])
def blocks(d,rep):
    g=folds(d,rep);dev=d['dev'];known=dev&np.isfinite(d['Y']).all(1)
    with np.load(f'u_inner_{rep}.npz') as f:
        assert np.array_equal(g,f['fold']) and f['source']==data_hash([ROOT/'frozen.json'])
        oof=f['oof'];inner=f['inner']
    data=[]
    for k in range(5):
        va=dev&(g==k);tr=known&(g!=k)
        assert not set(d['family'][tr])&set(d['family'][va])
        data.append(block(d,tr,va,inner[k]))
    return data,oof[dev]
def block(d,tr,va,pred):
    err=d['Y'][tr]-pred[tr]
    assert np.isfinite(err).all()
    z=Z[tr];mu=z.mean(0);sd=z.std(0)
    scale=1./np.where(sd>1e-8,sd,1.)
    a=(z-mu)*scale
    spread=np.log1p(Z[tr,60:70].sum(1))
    return (a.T.copy(),np.c_[err.mean(1),err[:,1]-err[:,0]],np.log1p(1000./(1.+d['pop'][tr])),
            spread,va[d['dev']],(Z[va]-mu)*scale,mu,scale)

def fit_correction(b,p):
    at,y,pop,spread,va,val,mu,scale=b
    idx=selected(p);mat=at[idx]
    a=np.vstack([np.ones(len(y)),mat])
    base=np.exp(-p['pop']*pop+p['spread']*spread)
    vectors=[]
    for j,key in enumerate(['reg','gap_reg']):
        reg=np.full(len(a),p[key]);reg[0]=p['intercept']
        w=base
        for _ in range(4):
            aw=a*w
            A=aw@a.T;A.flat[::len(A)+1]+=reg
            coef=solve(A,aw@y[:,j],assume_a='pos',check_finite=False)
            w=base/np.hypot(1.,(coef@a-y[:,j])/p['robust'])
        vectors.append(coef)
    mid,gap=vectors
    return np.stack([mid-.5*gap,mid+.5*gap],axis=1)
def evaluate(p,rep=0):
    blocks_,prior=DATA[rep]
    pred=prior.copy();idx=selected(p)
    for b in blocks_:
        coef=fit_correction(b,p)
        pred[b[4]]+=coef[0]+b[5][:,idx]@coef[1:]
    return joint.quality(pred[None])[0]
def setup(d,rep):
    joint.M=d['dev'];joint.Y=d['Y'][joint.M]
    with np.load(f'u_val_{rep}.npz') as file:
        assert np.array_equal(file['fold'],folds(d,rep))
        joint.V=file['target'][joint.M]
    h=d['hand'][joint.M,:,:,1,8];span=(np.ptp(h,axis=1)/h.mean(1)).mean(1)
    joint.SP=span>=np.quantile(span,.75)

def main():
    global DATA,Z
    d=load();init(d);Z=features(d).reshape(len(d['dev']),100)
    DATA={0:blocks(d,0)};setup(d,0)
    frozen=json.loads((ROOT/'frozen.json').read_text())
    assert np.allclose(joint.quality(DATA[0][1][None])[0],frozen['scores'],rtol=0,atol=1.e-8)
    best=evolve('lamp',[BASE/'lamp_long.py',BASE/'joint.py',BASE/'nested.py',T/'batch.py',
        ROOT/'frozen.json','u_inner_0.npz','u_val_0.npz'],proposal,evaluate,joint.FIELDS)
    checks=[];scores=[]
    for rep in [1,2,3]:
        DATA[rep]=blocks(d,rep);setup(d,rep)
        base=joint.quality(DATA[rep][1][None])[0]
        vals=[base]+[evaluate(r['params'],rep) for r in best]
        scores.append(vals)
        checks.append([0,0,rep,*base])
        checks.extend([[r['n'],r['k'],rep,*v] for r,v in zip(best,vals[1:])])
    save('lamp_confirm.tsv',['round','candidate','split',*joint.FIELDS],checks)
    vals=np.array(scores);avg=vals.mean(0)
    assert np.allclose(avg[0],frozen['confirmation'],rtol=0,atol=1.e-8)
    passing=[i for i in range(1,len(avg)) if (avg[i,1:6]<=avg[0,1:6]).all() and avg[i,7:].sum()<=avg[0,7:].sum()
        and avg[i,0]<avg[0,0] and sum(vals[:,i,0]<vals[:,0,0])>=2]
    i=min(passing or range(1,len(avg)),key=lambda i:avg[i,0])
    winner=best[i-1]
    result=dict(choice=winner,qualified=bool(passing),confirmation=avg[i].tolist(),baseline=avg[0].tolist())
    if passing:
        p=winner['params'];idx=selected(p)
        tr=d['dev']&np.isfinite(d['Y']).all(1)
        pred=np.full_like(d['Y'],np.nan);pred[d['dev']]=DATA[0][1]
        b=block(d,tr,~d['dev'],pred);coef=fit_correction(b,p)
        w=np.zeros((101,2));w[1+idx]=coef[1:]*b[-1][idx,None];w[0]=coef[0]-b[-2]@w[1:]
        result['correction']=w.tolist()
    dump(ROOT/'lamp_final.json',result)
    print(winner['n'],winner['k'],bool(passing),avg[[0,i]])
if __name__=='__main__':main()
