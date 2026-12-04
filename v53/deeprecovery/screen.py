"""개발 5분할 저차원 근사에서 가중치·비음수 게이지 가격을 후보마다 재적합한다."""
import json
import os
from pathlib import Path

import numpy as np
from scipy.linalg import cho_factor,cho_solve
from scipy.optimize import nnls
from scipy.spatial.distance import cdist

from movement_inputs import MODEL,base_fold,design,latent,stars,stats

ROUNDS=1024
WIDTH=4


def proposals(round_number,elite):
    rng=np.random.default_rng([53409,round_number])
    for index in range(WIDTH):
        a=10**rng.uniform(-1.9,-.05,3)
        price=10**rng.uniform(-.9,.9,3)
        q=np.r_[a,price,10.**rng.uniform(-2.2,-.72),10.**rng.uniform(-1.,.2)]
        if elite and index<2:
            p=elite[0 if index==0 else int(rng.integers(len(elite)))]['params']
            old=np.r_[p['action'],p['price'],p['ridge'],p['aux']]
            move=rng.uniform(.03,.48,len(q))
            q=np.exp((1-move)*np.log(old)+move*np.log(q))
        yield {'action':q[:3].tolist(),'price':q[3:6].tolist(),'ridge':q[6],'aux':q[7]}


def compact(d,z,w,neutral,train,rep):
    mu=z[train].mean(0);sd=z[train].std(0)
    x=(z-mu)*w/np.where(sd>1e-8,sd,1.)
    _,_,vt=np.linalg.svd(x[train],full_matrices=False)
    # Fixed centers and loadings use only training charts from this fold.
    idx=np.flatnonzero(train)
    chosen=np.random.default_rng([53071,rep]).choice(idx,40,replace=False)
    phi=np.exp(-MODEL.gamma*cdist(x,x[chosen],'sqeuclidean'))
    extra=(neutral-neutral[train].mean(0))/np.where(neutral[train].std(0)>1e-8,neutral[train].std(0),1.)
    return np.column_stack((np.ones(len(x)),x@vt[:36].T,phi,extra))


def crossproducts(x,cost,y,weight):
    a=np.c_[x,cost]
    return (a.T*weight)@np.column_stack((a,y))


def blocks(d,neutral,costs,root):
    groups=[]
    z,w=design(d,0,MODEL)
    for k in range(5):
        tr,te,path,old,oldpart=base_fold(d,0,k,root)
        known=tr&np.isfinite(d['Y'][:,0])
        with np.load(path) as a: aux=a['easy']
        un=tr&~known&np.isfinite(aux[:,0])
        xx=compact(d,z,w,neutral,known,k)
        c=np.column_stack((d['F'][0],costs))
        base=(1.+1000./(d['pop']+1))**(-.3)
        # Both targets use the same held-family split. The main target is
        # latent EASY, since S's direct EASY blend is entirely on that scale.
        gr1=crossproducts(xx[known],c[known],latent(d['Y'][known,0],d['m']),base[known])
        gr2=crossproducts(xx[un],c[un],latent(aux[un,0],d['m']),base[un]/(1.+60./aux[un,2]))
        paired=known&np.isfinite(d['Y'][:,1])
        ygap=np.log(d['Y'][paired,1]-d['Y'][paired,0]+.05)
        grgap=crossproducts(xx[paired],-np.arcsinh(c[paired]),ygap,base[paired])
        # The gap price in screening acts on scaled asinh(cost). The final
        # model re-solves on the exact S nonlinearity, asinh(scaled cost).
        va=te&np.isfinite(d['Y'][:,0])
        v=va[te]
        groups.append((va,xx[va],c[va],old[v],oldpart[v],gr1,gr2,grgap))
    return groups


def solve(gram,dim,diag,price):
    x=gram.copy()
    x[np.arange(dim),np.arange(dim)]+=diag
    i=np.arange(dim,dim+len(price))
    x[i,i]+=price
    solved=cho_solve(cho_factor(x[:dim,:dim],check_finite=False),x[:dim,dim:],check_finite=False)
    schur=x[dim:,dim:]-x[dim:,:dim]@solved
    root=np.linalg.cholesky(schur[:,:-1])
    cost=nnls(root.T,np.linalg.solve(root,schur[:,-1]))[0]
    return solved[:,-1]-solved[:,:-1]@cost,cost


def score(q,b,d):
    pred=[]; truth=[]
    action=np.repeat(q['action'],8)/np.sqrt(8.)
    reg=q['ridge']*np.r_[.001,np.ones(36),np.full(40,.5),1./action**2]
    penalty=np.r_[np.ones(3),1./np.repeat(q['price'],7)**2]
    for va,x,c,old,part,gr1,gr2,grgap in b:
        coef,p=solve(gr1+q['aux']*gr2,x.shape[1],reg,penalty)
        cg,pg=solve(grgap,x.shape[1],reg*.25/q['ridge'],penalty)
        direct=stars(x@coef+c@p,d['m'])
        loggap=x@cg-np.arcsinh(c)@pg
        easy=old[:,0]+.8*(.7*direct-.30*np.exp(loggap)-part)
        pred.append(np.c_[easy,old[:,1]])
        truth.append(d['Y'][va])
    return stats(np.concatenate(pred),np.concatenate(truth))


def search(d,neutral,costs,root):
    b=blocks(d,neutral,costs,root)
    log=root/'screen.jsonl'
    rows=[]
    if log.exists():
        data=log.read_bytes()
        if data and not data.endswith(b'\n'):
            data=data[:data.rfind(b'\n')+1]
            with log.open('r+b') as f: f.truncate(len(data))
        rows=[json.loads(line) for line in data.splitlines()]
    if len(rows)>ROUNDS: raise ValueError('회차 수 불일치')
    elite=[]; seen=set(); all_rows=[]
    with log.open('a') as out:
        for r in range(1,ROUNDS+1):
            qs=list(proposals(r,elite))
            if r<=len(rows):
                group=rows[r-1]
                assert [x['params'] for x in group]==qs
            else:
                group=[{'round':r,'trial':i,'params':q,'scores':score(q,b,d).tolist()}
                       for i,q in enumerate(qs)]
                out.write(json.dumps(group,allow_nan=False)+'\n')
                out.flush()
                if r%16==0: os.fsync(out.fileno())
            keys={json.dumps(v['params'],sort_keys=True) for v in group}
            assert len(keys)==WIDTH and not keys&seen
            seen.update(keys)
            all_rows.extend(group)
            elite=sorted(elite+group,key=lambda a:(a['scores'][0],a['round'],a['trial']))[:16]
            if r%128==0 or r==1: print('screen',r,len(seen),elite[0]['scores'][:4],flush=True)
    return elite,all_rows
