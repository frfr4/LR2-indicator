"""Evaluate chart models on whole development families. No evaluation song enters selection."""
from training import *
from dataclasses import dataclass
@dataclass(frozen=True)
class Spec:
    view:str='combined'
    gamma:float=.09
    ridge:float=.014
    scale:float=.65
    aux:float=0.
    robust:float=1.
    linear:float=.75
    gain:float=1.
    extras:float=0.

def tuning(d,j,view):
    x=d['hand']
    # n x order x controller x moment x action
    whole=x[:,:,:,1,:];light=x[:,:,:,0,:]
    end=x[:,:,:,4,:];tail=x[:,:,:,5,:];eight=x[:,:,:,2,:]
    values=np.stack([whole,tail,end] if j==0 else [whole,light,eight],axis=3)
    primary=values[:,0].mean(1)
    avg=values.mean((1,2))
    cv=values.std((1,2))/(1.+avg)
    key=values[:,:,0].mean(1)
    pad=values[:,:,1].mean(1)
    def flat(v):return v.reshape(len(v),-1)
    effort=values[:,:,:,:,[8,9]]
    mass=effort.mean((1,2))
    if view=='none':return np.empty((len(x),0))
    if view=='original':return flat(np.log1p(primary))
    if view=='mean':return flat(np.log1p(avg))
    if view=='spread':return np.c_[flat(np.log1p(avg)),flat(cv)]
    if view=='device':return np.c_[flat(np.log1p(key)),flat(np.log1p(pad))]
    if view=='combined':return np.c_[flat(np.log1p(avg)),flat(np.log1p(primary)),flat(effort.std((1,2))/(1.+mass))]
    if view=='effort':return np.c_[flat(np.log1p(mass)),flat(np.log1p(effort.min((1,2)))),flat(np.log1p(effort.max((1,2))))]
    if view=='physical':return np.c_[flat(np.log1p(avg)),flat(np.log1p(effort.min((1,2)))),flat(np.log1p(effort.max((1,2))))]
    raise ValueError(view)

def design(d,j,s):
    base=d['Z'][j]
    hand=tuning(d,j,s.view)
    weights=old.design(base,j)/np.sqrt(base.shape[1])
    extra=np.full(hand.shape[1],s.scale/np.sqrt(hand.shape[1] or 1))
    if s.extras:
        a=d['sequence'][:,[3,4,5] if not j else [0,1,2]]
        order=np.log1p(a).reshape(len(a),-1)
        # Ratios of suffix/whole effort and peak/mean expose the location
        # of the hardest reading without imposing a particular duration.
        contrast=np.log1p(a[:,0 if not j else 2])-np.log1p(d['sequence'][:,1 if not j else 0])
        return np.c_[base,hand,order,contrast],np.r_[weights,extra,np.full(48,s.extras/np.sqrt(48))]
    return np.c_[base,hand],np.r_[weights,extra]

def learn(z,weight,f,j,s,pop,y,dev,m,aux,paired=None):
    use=dev&np.isfinite(y);extra=dev&~np.isfinite(y)&np.isfinite(aux[:,0])&(s.aux>0.)
    joint=use|extra
    mu=z[use].mean(0);sigma=z[use].std(0)
    scale=weight/np.where(sigma>1.e-8,sigma,1.)
    A=(z[joint]-mu)*scale
    gram=kernel(A,A,s.gamma,s.linear)
    base=(1.+1000./(pop[joint]+1))**.30
    # Never substitute auxiliary targets for known anchors.
    if extra.any():
        base[extra[joint]]*=(1.+60./aux[extra,2])/s.aux
    base=base**s.gain
    diag=base
    target=np.where(use,y,aux[:,0])[joint]
    target=np.c_[target,latent(target,m)]
    F=f[joint]
    for _ in range(4 if s.robust else 1):
        chol=cho_factor(gram+np.diag(s.ridge*diag))
        solved=cho_solve(chol,np.c_[target,F])
        y0=solved[:,:2];f0=solved[:,2:]
        G=F.T@f0;h=F.T@y0
        root=np.linalg.cholesky(G+np.eye(G.shape[0]))
        cost=np.array([nnls(root.T,np.linalg.solve(root,v))[0] for v in h.T]).T
        alpha=y0-f0@cost
        error=target-gram@alpha-F@cost
        if s.robust:diag=base*np.hypot(1.,error[:,0]/((1.+j)*s.robust))
    # Recovery advantage has only direct supervision from paired anchors.
    if paired is not None:
        both=use[joint]&np.isfinite(paired[joint]);K=gram[both][:,both]
        gap=paired[joint][both]-y[joint][both];assert np.all(gap>=0.)
        label=np.log(gap+.05);G=np.arcsinh(F[both]);diag=base[both]
        for _ in range(4):
            chol=cho_factor(K+np.diag(.25*diag))
            yt=cho_solve(chol,label);ft=cho_solve(chol,G)
            root=np.linalg.cholesky(G.T@ft+np.eye(G.shape[1]))
            price=nnls(root.T,np.linalg.solve(root,-G.T@yt))[0]
            coef=yt+ft@price
            diag=base[both]*np.hypot(1.,(label-K@coef+G@price)/.5)
        third=np.zeros(len(alpha));third[both]=coef
        alpha=np.c_[alpha,third];cost=np.c_[cost,price]
    assert (cost>=0.).all() and np.all(np.isfinite(alpha))
    return mu,scale,A,alpha,cost
def infer(z,f,model,s):
    mu,scale,A,alpha,cost=model
    neutral=kernel((z-mu)*scale,A,s.gamma,s.linear)@alpha
    real=neutral+f@cost
    if neutral.shape[1]==3:real[:,2]=np.exp(neutral[:,2]-np.arcsinh(f)@cost[:,2])
    return np.c_[real[:,:2],neutral[:,:2],real[:,2:]]
def predict(raw,m,e=.65,h=.5,share=.5):
    ez,hz=raw
    def mix(x,w):return (1.-w)*x[:,0]+w*stars(x[:,1],m)
    easy=mix(ez,e);hard=mix(hz,h)
    adv=mix(hz[:,2:4],h)-ez[:,4]
    return np.c_[(1.-share)*easy+share*adv,hard]

def cross(d,s):
    out=[np.zeros((len(d['md']),n)) for n in [5,4]]
    z=[design(d,j,s) for j in (0,1)]
    for k in range(5):
        train=d['dev']&(d['fold']!=k)
        test=d['dev']&(d['fold']==k)&np.isfinite(d['Y'][:,0])
        assert not set(d['family'][train])&set(d['family'][test])
        with np.load('s_aux_'+str(k)+'.npz') as aux:
            for j,name in enumerate(['easy','hard']):
                model=learn(*z[j],d['F'][j],j,s,d['pop'],d['Y'][:,j],train,d['m'],aux[name],d['Y'][:,1] if not j else None)
                out[j][test]=infer(z[j][0][test],d['F'][j][test],model,s)
    return out

def initial():
    yield 'R',Spec('none')
    for v in ['original','mean','device','spread','combined','effort','physical']:
        yield v,Spec(v)
    for v in ['mean','physical']:
        for gamma,ridge in [(.04,.008),(.16,.045),(.30,.085),(.5,.16),(.8,.35)]:
            yield f'{v}_g{gamma}',Spec(v,gamma,ridge)
    for aux in [.1,.33,.66,1.]:
        yield 'aux_'+str(aux),Spec('physical',.16,.045,.65,aux)

def evaluate(d,grid,path):
    dev=d['dev'];result=[]
    for name,s in grid:
        raw=cross(d,s)
        np.savez('s_cv_'+name+'.npz',e=raw[0],h=raw[1])
        vals=metric(predict(raw,d['m'])[dev],d['Y'][dev])
        result.append([name,*vars(s).values(),*vals])
        print(name,*vals,flush=True)
        write(path,['model',*vars(s),*METRICS],result)
if __name__=='__main__':evaluate(load(),initial(),'candidates.tsv')
