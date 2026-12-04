"""Second search over the joint recovery target, retaining monotone gauge costs."""
from batch import *

@dataclass(frozen=True)
class Pair:
    shift:float=.30
    reg:float=.08
    robust:float=.5
    price:float=1.
    subtract:float=1.
    population:float=.30
    damage:float=1.

def prepare(d,X,s,tr,test):
    z,w=X[0];a=tr&np.isfinite(d['Y'][:,0]);both=a&np.isfinite(d['Y'][:,1])
    mu=z[a].mean(0);sd=z[a].std(0)
    B=(z-mu)*(scale(w,s)/np.where(sd>1.e-8,sd,1.))
    return (both,kernel(B[both],B[both],s),kernel(B[test],B[both],s),
            d['Y'][both,1]-d['Y'][both,0],-np.arcsinh(d['F'][0,both]),d['F'][1,both,:2],
            -np.arcsinh(d['F'][0,test]),1.+1000./(1+d['pop'][both]))

def solve(block,c):
    both,K,val,gap,E,H,F,freq=block
    # Keep the HARD header's contribution in the training equation, then
    # evaluate at normal HARD loss. This keeps EASY independent of HARD POOR.
    X=np.c_[E,c.damage*H];y=np.log(gap+c.shift)
    base=freq**c.population;diag=base
    for _ in range(4):
        C=K.copy(order='F');C.flat[::len(C)+1]+=c.reg*diag
        cf=cho_factor(C,overwrite_a=True,check_finite=False)
        tmp=cho_solve(cf,np.c_[y,X],check_finite=False)
        yt=tmp[:,0];xt=tmp[:,1:]
        root=np.linalg.cholesky(X.T@xt+c.price*np.eye(X.shape[1]))
        price=nnls(root.T,np.linalg.solve(root,X.T@yt))[0]
        coef=yt-xt@price
        diag=base*np.hypot(1.,c.reg*diag*coef/c.robust)
    adv=np.exp(val@coef+F@price[:3])-c.shift*c.subtract
    assert np.isfinite(adv).all()
    return coef,price[:3],adv
def replace_gap(d,X,s,tr,aux,model,c):
    use=tr&(np.isfinite(d['Y'][:,0])|np.isfinite(aux[:,0]))
    block=prepare(d,X,s,tr,np.zeros(len(tr),bool))
    beta,cost,_=solve(block,c)
    model[3][:,2]=0.
    model[3][block[0][use],2]=beta
    model[4][:,2]=cost

def blocks(d,X,s,repeat):
    v=np.isfinite(d['Y'][:,0])
    g=folds(d,repeat)
    return [(g[v]==f,prepare(d,X,s,d['dev']&(g!=f),v&(g==f))) for f in range(5)]
def paired_raw(raw,B,c):
    e=raw[0].copy()
    for sel,block in B:e[sel,4]=solve(block,c)[2]
    return [e,raw[1]]
def pool(n,record):
    rng=np.random.default_rng([53021,n])
    bounds=np.array([[.02,5.],[.002,1.2],[.05,3.],[.03,15.],[0.,1.],[0.,1.],[0.,6.]])
    for k in range(6):
        if n==1 and k==0:yield Pair();continue
        if n==1 and k==1:yield Pair(1.,.02,.3,.2,1.,.3,2.);continue
        if n==1 or k>=4:
            v=np.exp(rng.uniform(np.log([.03,.01,.15,.07,.1,.05,.1]),np.log(bounds[:,1])))
            v[4]=1.
        else:
            v=np.array(list(record['gap'].values()))
            v*=np.exp(rng.normal(0.,.53,7));v[4]=1. if k<2 else rng.uniform(.6,1.)
        yield Pair(*np.clip(v,*bounds.T).round(7).tolist())
def pair_loss(P,y):
    g=np.diff(P-y,axis=2)[:,:,0]
    return loss(P,y)+2.*np.nanmean(abs(g),axis=1)+.3*abs(np.nanmean(g,axis=1))
def tune(raw,r,m,y,candidate):
    e,h=candidate['weights'][:2]
    choices=[[e,h,p,t] for p in [.10,.2,.3,.4,.5,.6,.7,.8] for t in [0.,.1,.2,.3,.4]]
    P=np.array([combine(raw,m,r,w) for w in choices])
    v=pair_loss(P,y);ix=int(np.argmin(v))
    return float(v[ix]),choices[ix],P[ix]
def main():
    d=load();X=init(d);y=d['Y'][np.isfinite(d['Y'][:,0])]
    key=data_hash([HERE/'model.py',HERE/'batch.py',HERE/'common.py','s_inputs.npz',*[auxpath(0,k) for k in range(5)]])
    history=json.loads((Path('t_checkpoints')/(key+'.json')).read_text())
    # An extended checkpoint can also be used to replay a shorter run.
    with (OUT/'trials.tsv').open() as f:
        active=[r['id'] for r in csv.DictReader(f,delimiter='\t')]
    history=history[:len(active)]
    assert [t['id'] for t in history]==active
    first=json.loads((OUT/'choice.json').read_text())
    source=min(history[1:],key=lambda t:t['loss'])
    s=Trial(**source['params']);raw=cross(d,X,s,0);r=reference(d,0);B=blocks(d,X,s,0)
    best=None;rows=[]
    for n in range(1,9):
        previous=best
        for k,c in enumerate(pool(n,previous)):
            val,weights,P=tune(paired_raw(raw,B,c),r,d['m'],y,source)
            item=describe(f'G{n:02d}_{k:02d}',n,s,weights,P,y)
            item.update(gap=asdict(c),parent=source['id'],joint=val)
            rows.append([item['id'],source['id'],round(val,8),*asdict(c).values(),*weights,*item['metrics']])
            if best is None or val<best['joint']:best=item
        save('paired_rounds.tsv',['id','parent','joint_loss',*asdict(Pair()),'easy_ability','hard_ability','gap_share','R_share',*METRICS],rows)
        print('gap',n,best['id'],best['metrics'][1::6],flush=True)
    # Apply the predeclared repeat checks to the additional joint candidate.
    results=[];items=[history[0],best]
    if first['id']!='S':items.insert(1,first)
    for repeat in (1,2,3):
        r=reference(d,repeat);cache={}
        for t in items:
            spec=Trial(**t['params'])
            if spec not in cache:cache[spec]=cross(d,X,spec,repeat)
            v=cache[spec]
            if 'gap' in t:v=paired_raw(v,blocks(d,X,spec,repeat),Pair(**t['gap']))
            p=combine(v,d['m'],r,t['weights'])
            results.append([repeat,t['id'],loss(p[None],y)[0],pair_loss(p[None],y)[0],*metric(p,y)])
    save('paired_check.tsv',['repeat','id','loss','joint_loss',*METRICS],results)
    def scores(t):return np.array([row[2:] for row in results if row[1]==t['id']])
    baseline=scores(items[0])
    def approved(t):
        v=scores(t)
        return ((v[:,0]<baseline[:,0]).sum()>=2 and
                (v.mean(0)[[0,3,9,15]]<=baseline.mean(0)[[0,3,9,15]]).all())
    winner=min([items[0],*[t for t in items[1:] if approved(t)]],key=lambda t:scores(t)[:,1].mean())
    dump(OUT/'frozen.json',winner)
    print('frozen',winner['id'],flush=True)
if __name__=='__main__':main()
