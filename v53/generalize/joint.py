"""Select on both public difficulties and out-of-family performance proxies."""
from engine import *
from itertools import product
from functools import partial

def inputs(d,X,c):
    # Transfer evidence about earlier attacks into EASY, remaining recovery into HARD.
    out=[]
    for j,(z,w) in enumerate(X):
        a=z.copy();other=X[1-j][0];p=c['early' if not j else 'late']
        for l,r in [(83,103),(115,151),(163,183)]:
            a[:,l:r]+=p*(other[:,l:r]-z[:,l:r])
        # Device-specific placement spread and systematic device difference are distinct.
        hands=d['hand'][:,:,:,1,:].mean(1)
        diff=abs(np.log1p(hands[:,0])-np.log1p(hands[:,1]))
        a[:,183:]+=c['device']*(diff-z[:,183:])
        out.append((a,w))
    return out

def prior(d,repeat):
    g=folds(d,repeat);s=Spec('none')
    raw=[np.zeros((len(g),n)) for n in [5,4]]
    for j in range(2):
        z,w=design(d,j,s)
        for f in range(5):
            tr=d['dev']&(g!=f);va=d['dev']&(g==f)
            aux=np.full((len(g),4),np.nan)
            model=old_fit(z,w,d['F'][j],j,s,d['pop'],d['Y'][:,j],tr,d['m'],aux,d['Y'][:,1] if j==0 else None)
            raw[j][va]=old_infer(z[va],d['F'][j,va],model,s)
    return predict([x[d['dev']] for x in raw],d['m'],.65,.5,.5)

def prepare(repeat):
    global R0,G,Y,V,M,SP
    G=folds(D,repeat);R0=prior(D,repeat)
    M=D['dev'];Y=D['Y'][M]
    with np.load(f'u_val_{repeat}.npz') as f:
        assert np.array_equal(f['fold'],G)
        V=f['target'][M]
    assert not (np.isfinite(V)&np.isfinite(Y)).any()
    h=D['hand'][M,:,:,1,8]
    v=(np.ptp(h,axis=1)/h.mean(1)).mean(1)
    SP=v>=np.quantile(v,.75)
def raw_predictions(c,repeat):
    s=Trial(**c['params']);A=inputs(D,X,c)
    raw=[np.empty((len(G),k)) for k in (5,4)]
    for f in range(5):
        tr=M&(G!=f);va=M&(G==f)
        assert not set(D['family'][tr])&set(D['family'][va])
        with np.load(auxpath(repeat,f)) as a:
            for j,name in enumerate(['easy','hard']):
                model=fit(D,j,s,A[j],tr,a[name])
                raw[j][va]=infer(A[j][0][va],D['F'][j,va],model,s)
    return [x[M] for x in raw]
def quality(P):
    def scores(y,sel):
        err=P-y
        parts=[err[:,:,0],err[:,:,1],err[:,:,1]-err[:,:,0]]
        return np.array([np.abs(e[:,sel&np.isfinite(e[0])]).mean(1) for e in parts])
    known=np.isfinite(Y[:,0])
    e,h,g=scores(Y,known)
    u,v,w=scores(V,~known)
    a,b,c=scores(Y,SP&known)
    # Keep player proxies separate. The two kinds of target have different precision.
    loss0=loss(P[:,known],Y[known])+.95*g+.56*(u+v)+.4*w+.30*(a+b+c)
    result=np.stack([loss0,e,h,g,u,v,w,a,b,c],axis=1)
    assert np.isfinite(result).all()
    return result

GRID=np.array(list(product([.7,1.],[.25,.5,.75,1.],[.15,.3,.45,.6],[0.,.15,.3,.45])))
def run(c,repeat):
    raw=raw_predictions(c,repeat)
    grid=GRID if 'weights' not in c else np.array([c['weights']])
    P=np.array([combine(raw,D['m'],R0,w) for w in grid])
    scores=quality(P);best=int(scores[:,0].argmin())
    return dict(c,weights=grid[best].tolist(),scores=scores[best].tolist())
def seeds():
    base=dict(id='S',params=asdict(Trial()),early=0.,late=0.,device=0.,weights=BASE_BLEND)
    previous=json.loads((ROOT/'extension/choice.json').read_text())
    ext=dict(base,id=previous['id'],params=previous['params'],weights=previous['weights'])
    return [base,ext]
def proposals(n,rows):
    rng=np.random.default_rng([53021,n])
    parents=sorted(rows,key=lambda r:r['scores'][0])[:8]
    for k in range(8):
        src=parents[k%len(parents)] if k<6 else seeds()[k-6]
        params=np.array(list(asdict(Trial(**src['params'])).values()))
        params[14]=params[14] or .20
        vec=np.array([src[x] for x in ['early','late','device']])
        if n==1 or k>=6:vec=rng.random(3)
        else:vec=abs(vec+rng.normal(0,.16,3))%1.
        mask=rng.uniform(size=len(params))<.55
        params[mask]*=np.exp(rng.normal(0,.22 if k<5 else .55,mask.sum()))
        params[15]+=rng.normal(0,.15)
        if k in (1,4,7):params[4]=np.exp(rng.uniform(-1.5,1.))
        s=Trial(*np.round(np.clip(params,*LIMITS.T),7).tolist())
        yield dict(id=f'U{n:02d}_{k:02d}',params=asdict(s),**dict(zip(['early','late','device'],vec.round(7).tolist())))
FIELDS=['loss','easy','hard','gap','proxy_easy','proxy_hard','proxy_gap','spread_easy','spread_hard','spread_gap']
def archive_joint(rows):
    save('joint.tsv',['id',*FIELDS,'early','late','device',*asdict(Trial()),'E','H','gap_share','R_share'],
        [[r['id'],*np.round(r['scores'],8),r['early'],r['late'],r['device'],*asdict(Trial(**r['params'])).values(),*r['weights']] for r in rows])
def main():
    global D,X
    redirect(ROOT);D=load();X=init(D)
    prepare(0)
    key=data_hash([BASE/f for f in ['engine.py','targets.py','joint.py']]+[T/f for f in ['model.py','common.py','batch.py']]+
                  [ROOT/'extension/choice.json','s_inputs.npz','u_val_0.npz',*[auxpath(0,k) for k in range(5)]])
    path=Path('u_checkpoint_'+key+'.json')
    if path.exists():rows=json.loads(path.read_text())
    else:rows=[run(r,0) for r in seeds()]
    for n in range(1,17):
        start=2+8*(n-1)
        tasks=list(proposals(n,rows[:start]))
        for i,prev in enumerate(rows[start:start+8]):
            assert all(prev[k]==v for k,v in tasks[i].items())
        if len(rows)<start+8:
            with pool() as p:
                for r in p.map(partial(run,repeat=0),tasks[len(rows)-start:]):
                    rows.append(r);dump(path,rows)
        archive_joint(rows[:start+8])
        best=min(rows[:start+8],key=lambda r:r['scores'][0])
        print(n,best['id'],np.round(best['scores'],5),flush=True)
    assert len({tuple(asdict(Trial(**r['params'])).values()) for r in rows})==130
    short=rows[:2]
    for r in sorted(rows[2:],key=lambda r:r['scores'][0]):
        if r['id'][:3] not in [s['id'][:3] for s in short]:short.append(r)
        if len(short)==10:break
    tests=[]
    for rep in [1,2,3]:
        prepare(rep)
        with pool() as p:tests.extend(p.map(partial(run,repeat=rep),short))
        print('confirmed',rep,flush=True)
    save('confirm.tsv',['repeat','id',*FIELDS],[[1+i//len(short),r['id'],*np.round(r['scores'],8)] for i,r in enumerate(tests)])
    results=np.array([r['scores'] for r in tests]).reshape(3,len(short),-1)
    avg=results.mean(0)
    ok=((avg[:,1:6]<=avg[0,1:6]).all(1)&(avg[:,7:].sum(1)<=avg[0,7:].sum())&
        ((results[:,:,0]<results[:,0:1,0]).sum(0)>=2))
    # If none qualify keep a diagnostic finalist, never replace S on this basis.
    i=min(np.flatnonzero(ok) if ok.any() else range(1,len(short)),key=lambda k:avg[k,0])
    winner=dict(short[i],qualified=bool(ok[i]),confirmation=avg[i].tolist(),baseline=avg[0].tolist())
    dump(ROOT/'frozen.json',winner)
    print(winner['id'],winner['qualified'],avg[[0,i]],flush=True)
if __name__=='__main__':main()
