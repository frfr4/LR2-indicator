"""2,000 rounds of direct EASY and HARD refits, alongside the independent residual search.

Keep only fold-local cross products for each source of supervision. Every candidate
re-solves the complete weighted linear model, including the physical gauge prices.
"""
from longrun import *
import joint,lamp_long
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import nnls
GROUPS=[6,49,18,30,12,36,12,30]
def proposal(rng,n,k,best):
    q=dict(detail=10**rng.uniform(-.7,1.),gesture=10**rng.uniform(-.7,1.),
        hand=10**rng.uniform(-.7,1.),extreme=10**rng.uniform(-.7,1.),
        sequence=10**rng.uniform(-.7,1.),relative=10**rng.uniform(-.7,1.),contrast=10**rng.uniform(-.7,1.),
        ridge=10**rng.uniform(-1.,2.6),price=10**rng.uniform(-1.,2.),aux=10**rng.uniform(-1.5,.6),
        hard_aux=10**rng.uniform(-.8,.8),hard_ridge=10**rng.uniform(-.9,.9),
        ability=rng.uniform(),hard_ability=rng.uniform(),share=rng.uniform(.1,1.))
    if not best or k==2:return q
    p=best[0 if k==0 else int(rng.integers(len(best)))]['params']
    for i,key in enumerate(q):
        if rng.uniform()<.1:continue
        ratio=rng.uniform(.02,.25)
        if i>=12:q[key]=p[key]+ratio*(q[key]-p[key])
        else:q[key]=np.exp((1.-ratio)*np.log(p[key])+ratio*np.log(q[key]))
    return q

def block(d,X,j,tr,va,aux):
    z,w=X[j];y=d['Y'][:,j]
    known=tr&np.isfinite(y);extra=tr&~known&np.isfinite(aux[:,0])
    assert not np.isfinite(aux[~tr,0]).any()
    mu=z[known].mean(0);sd=z[known].std(0)
    factor=1./np.where(sd>1.e-8,sd,1.)
    mat=np.c_[np.ones(len(z)),(z-mu)*factor,d['F'][j]]
    def gram(sel,target,weight):
        A=mat[sel]
        b=np.c_[target,latent(target,d['m'])]
        return (A.T*weight)@np.c_[A,b]
    weights=(1.+1000./(d['pop']+1))**(-.30)
    a=gram(known,y[known],weights[known])
    b=gram(extra,aux[extra,0],weights[extra]/(1.+60./aux[extra,2]))
    return a,b,mat[va],mu,factor

def fit_direct(b,p,j):
    a,aux,z,mu,scale=b
    G=a+p['aux']*(p['hard_aux'] if j else 1.)*aux
    reg=p['ridge']*(p['hard_ridge'] if j else 1.)
    diagonal=reg*np.repeat([1.,*[p[k] for k in ['detail','gesture','hand','extreme','sequence','relative','contrast']]],GROUPS)
    i=194
    G[np.arange(1,i),np.arange(1,i)]+=diagonal
    G[np.arange(i,i+3),np.arange(i,i+3)]+=p['price']
    H=cho_factor(G[:i,:i],check_finite=False)
    tmp=cho_solve(H,G[:i,i:],check_finite=False)
    # Eliminate unconstrained coefficients, then solve the three gauge prices.
    reduced=G[i:,i:]-G[i:,:i]@tmp
    root=np.linalg.cholesky(reduced[:,:3])
    rhs=np.linalg.solve(root,reduced[:,3:])
    prices=np.array([nnls(root.T,x)[0] for x in rhs.T]).T
    coef=np.vstack([tmp[:,3:]-tmp[:,:3]@prices,prices])
    assert np.isfinite(coef).all() and (prices>=0).all()
    return coef

def prepare(d,rep):
    g=folds(d,rep);dev=d['dev']
    sets=[]
    for f in range(5):
        tr=dev&(g!=f);va=dev&(g==f)
        assert not set(d['family'][tr])&set(d['family'][va])
        with np.load(auxpath(rep,f)) as a:
            sets.append((va[dev],[block(d,X,j,tr,va,a[name]) for j,name in enumerate(['easy','hard'])]))
    with np.load(f'u_inner_{rep}.npz') as a:
        assert np.array_equal(a['fold'],g) and a['source']==data_hash([ROOT/'frozen.json'])
        prior=a['oof'][dev]
    return sets,prior
def evaluate(p,rep=0):
    sets,prior=DATA[rep];pred=np.empty_like(prior)
    for va,blocks in sets:
        for j,b in enumerate(blocks):
            c=fit_direct(b,p,j);z=b[2]@c
            w=p['hard_ability' if j else 'ability']
            pred[va,j]=(1.-w)*z[:,0]+w*stars(z[:,1],D['m'])
    P=prior+p['share']*(pred-prior)
    return joint.quality(P[None])[0]
def main():
    global D,X,DATA
    frozen=json.loads((ROOT/'frozen.json').read_text())
    D=load();X=joint.inputs(D,init(D),frozen)
    DATA={0:prepare(D,0)};lamp_long.setup(D,0)
    assert np.allclose(joint.quality(DATA[0][1][None])[0],frozen['scores'],atol=1.e-8,rtol=0.)
    best=evolve('direct',[BASE/'direct.py',BASE/'lamp_long.py',BASE/'joint.py',T/'batch.py',T/'model.py',
        ROOT/'frozen.json','u_inner_0.npz','u_val_0.npz',*[auxpath(0,k) for k in range(5)]],proposal,evaluate,joint.FIELDS)
    checks=[];scores=[]
    for rep in [1,2,3]:
        DATA[rep]=prepare(D,rep);lamp_long.setup(D,rep)
        base=joint.quality(DATA[rep][1][None])[0]
        vals=[base]+[evaluate(r['params'],rep) for r in best];scores.append(vals)
        checks.append([0,0,rep,*base])
        checks.extend([[r['n'],r['k'],rep,*v] for r,v in zip(best,vals[1:])])
    save('direct_confirm.tsv',['round','candidate','split',*joint.FIELDS],checks)
    vals=np.array(scores);avg=vals.mean(0)
    assert np.allclose(avg[0],frozen['confirmation'],rtol=0,atol=1.e-8)
    passing=[i for i in range(1,len(avg)) if (avg[i,1:6]<=avg[0,1:6]).all() and avg[i,7:].sum()<=avg[0,7:].sum()
        and avg[i,0]<avg[0,0] and sum(vals[:,i,0]<vals[:,0,0])>=2]
    i=min(passing or range(1,len(avg)),key=lambda i:avg[i,0])
    winner=best[i-1]
    result=dict(choice=winner,qualified=bool(passing),confirmation=avg[i].tolist(),baseline=avg[0].tolist())
    dump(ROOT/'direct_final.json',result)
    print(winner['n'],winner['k'],bool(passing),avg[[0,i]])
if __name__=='__main__':main()
