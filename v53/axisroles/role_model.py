"""분리된 손동작 가격을 개발 곡군의 절대오차·양성·쌍대 비교로 적합한다."""
import hashlib
import numpy as np
from scipy.optimize import minimize

BLOCKS = (slice(0,2),slice(2,5))
GRID = (1,2,4)


def folds(family, repeat):
    return np.array([int(hashlib.sha256(f'role-{repeat}-{v}'.encode()).hexdigest()[:8],16)%3 for v in family])


def proposal(n, k, history):
    rng = np.random.default_rng([53023,n,k])
    ranges = dict(power=(.65,1.4),reg=(-2.6,-.5),rank=(-.6,.65),
                  mention=(-.9,.3),synth=(-1.3,.30),margin=(8.,50.),strong=(.65,.88))
    p = {key:float(rng.uniform(lo,hi)) for key,(lo,hi) in ranges.items()}
    p['moment'] = int(rng.choice(GRID))
    if len(history) >= 9 and k != 2:
        best = sorted(history,key=lambda row:row['loss'])[:8]
        anchor = best[0 if k==0 else int(rng.integers(len(best)))]['p']
        for key in ranges:
            if rng.random() < .75:
                p[key] = .75*anchor[key]+.25*p[key]
        if rng.random() < .75:
            p['moment'] = anchor['moment']
    return p


def design(d, p):
    k = p['moment']
    return np.mean(d['work'][:,1]**k,axis=1)**(p['power']/k) / 10.**p['power']


def pair_design(d,p,j):
    rows=d['synthetic'][j]
    block=BLOCKS[j]
    a=(rows[:,2:7][:,block]/10.)**p['power']-(rows[:,7:12][:,block]/10.)**p['power']
    diff=rows[:,0]-rows[:,1]
    group=np.arange(len(rows))//36
    return a,diff,group


def fit(d, p, features, train, j, pair, synthetic_train):
    axis=3+j
    x=d['x'][:,axis]
    a=features[:,BLOCKS[j]]
    chunks=[]
    def add(design, target, weight, kind, mass):
        if len(target):
            # The total contribution of a group is invariant to the number
            # of chart variants or repeated measurements it contains.
            chunks.append((design,target,weight*(mass/weight.sum()),np.full(len(target),kind)))
    lead=d['x'].argmax(1)
    sel=train & (lead==axis) & np.isfinite(d['y'])
    add(a[sel],d['y'][sel]-x[sel],d['family_weight'][sel],0,1.)
    for labels, mass in [(d['role'],10**p['rank']),(d['mentions'],10**p['mention'])]:
        positive=labels[:,axis]
        sel=train & positive
        # An explicit co-role or mention asks that the axis be strong. A
        # single specialist nomination is additionally a candidate for first.
        floor=np.where((labels.sum(1)==1)&(labels is d['role']),1.,p['strong'])
        add(a[sel],floor[sel]*d['primary_peak'][sel]-x[sel],d['family_weight'][sel],-1,mass)
        # Protect each stated co-role as the returns rise. Unmentioned roles
        # carry no individual negative targets. An already missed declaration
        # supplies zero tolerated further increase, never a price reduction.
        for other in (0,1,2,5):
            sel=train & labels[:,other]
            score=d['x'][:,(0,1,2,3,4,6)[other]]
            room=np.maximum(0.,score[sel]/p['strong']-x[sel])
            add(a[sel],room,d['family_weight'][sel],1,mass/4)
    syn,base,_=pair
    sel=synthetic_train
    add(syn[sel],p['margin']-base[sel],np.ones(sum(sel)),-1,10**p['synth'])
    A,B,W,kind=(np.concatenate(v) for v in zip(*chunks))
    reg=10**p['reg']
    def objective(z):
        residual=A@z-B
        residual=np.where((kind==-1)&(residual>0)|(kind==1)&(residual<0),0.,residual)
        robust=np.hypot(1.,residual/38.)
        return (np.sum(W*residual**2/(robust+1))+.5*reg*(z@z),
                A.T@(W*residual/robust)+reg*z)
    out=minimize(objective,np.zeros(a.shape[1]),method='L-BFGS-B',jac=True,
                 bounds=[(0.,None)]*a.shape[1],options=dict(maxiter=100,maxls=64,ftol=1.e-11,gtol=1.e-7))
    if not out.success:
        # SLSQP uses a different line search on the same convex loss. Check
        # both the solver status and the feasible projected gradient.
        out=minimize(objective,out.x,method='SLSQP',jac=True,bounds=[(0.,None)]*a.shape[1],
                     options=dict(maxiter=120,ftol=1.e-12))
        gradient=objective(out.x)[1]
        projected=np.where(out.x<=1.e-8,np.minimum(gradient,0.),gradient)
        if not out.success or np.linalg.norm(projected,np.inf)>1.e-4:
            raise RuntimeError((out.message,projected))
    return out.x


def score(d,z,dev,synth_gap):
    x=d['x'][dev]; target=d['y'][dev]; sel=np.isfinite(target)
    err=abs(z[dev].max(1)[sel]-target[sel])
    role=d['role'][dev]; mentions=d['mentions'][dev]; six=z[dev][:,[0,1,2,3,4,6]]
    peak=six.max(1,keepdims=True)
    def shortfall(labels):
        positive=np.maximum(0.,.80*peak-six)
        return float(positive[labels].mean())
    # Only positive registrations enter role loss. A specialist single is
    # evaluated for top rank separately on its own confirmed axes.
    one=(role.sum(1)==1)
    strong=shortfall(role); coexist=shortfall(mentions)
    rankgap=np.mean(peak[one,0]-six[one][role[one]])
    synthetic=np.mean(np.maximum(0.,20.-np.array(synth_gap)))
    loss=err.mean()+.15*np.quantile(err,.9)+.25*strong+.20*coexist+.18*rankgap+.3*synthetic
    return float(loss),[float(v) for v in (err.mean(),np.quantile(err,.9),strong,coexist,rankgap,synthetic)]


def evaluate(d,p,group,rep):
    a=design(d,p); z=d['x'].copy(); synth_gaps=[]
    pairs=[pair_design(d,p,j) for j in range(2)]
    weights=[]
    for f in range(3):
        train=d['dev']&(group!=f); val=d['dev']&(group==f)
        for j,(syn,base,which) in enumerate(pairs):
            sg=(which+rep+j)%3
            coef=fit(d,p,a,train,j,pairs[j],sg!=f)
            z[val,3+j] += a[val,BLOCKS[j]]@coef
            synth_gaps.extend(base[sg==f]+syn[sg==f]@coef)
            weights.extend(coef.tolist())
    loss,metrics=score(d,z,d['dev'],synth_gaps)
    fingerprint=hashlib.sha256(np.ascontiguousarray(z[d['dev'],3:5]).tobytes()).hexdigest()
    return loss,metrics,fingerprint,weights
