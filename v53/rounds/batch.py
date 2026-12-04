"""Sequential population search. Checkpoint every completed fit outside the source tree."""
from model import *
from search import Spec,learn as old_fit,infer as old_infer
from itertools import product
import argparse
from functools import lru_cache

SEED=53020
ROUNDS=16
WIDTH=10
BASE_BLEND=[1.,.5,.3,.2]
# Bounds govern experiments on hyperparameters only.
LIMITS=np.array([[.018,.65],[.001,.22],[.025,3],[.08,3],[.08,4],[.02,.9],[.008,1.5],[.05,10],
                 [.15,3.],[.1,3.],[.1,2.],[.04,2.],[.1,2.5],[.04,3.],[.01,1.5],[0.,1.]])
def propose(round_no,rows):
    rng=np.random.default_rng([SEED,round_no])
    best=sorted(rows,key=lambda r:(r['loss'],r['id']))[:10]
    vectors=[np.array(list(asdict(Trial(**item['params'])).values())) for item in best]
    start=np.array(list(asdict(Trial(contrast=.25,rational=.45)).values()))
    for ix in range(WIDTH):
        if round_no==1 and ix<4:
            yield [Trial(contrast=.3),Trial(rational=1.),Trial(rational=.6,contrast=.35),
                   Trial(contrast=.12,gamma=.07,ridge=.009,robust=.4,linear=.15)][ix]
            continue
        if ix>=8 or not best:
            center=start.copy();amplitude=.88
        elif ix<4:
            center=vectors[0].copy();amplitude=.40 if round_no<8 else .25
        else:
            i,k=rng.choice(len(best),2,replace=False)
            center=np.sqrt(vectors[i]*vectors[k]);amplitude=.52
        if ix<2 and best:
            # Alternate between changing movement weights and the solver.
            mask=np.arange(len(center))<8
            if ix==1:mask=~mask
        else:mask=rng.uniform(size=len(center))<.7
        center[mask]*=np.exp(rng.normal(0.,amplitude,mask.sum()))
        center[-1]=rng.uniform() if ix>=8 else center[-1]+rng.normal(0.,.22)
        center=np.clip(center,*LIMITS.T)
        yield Trial(*np.round(center,7).tolist())

def reference(d,repeat):
    valid=np.isfinite(d['Y'][:,0]);g=folds(d,repeat)
    raw=[np.zeros((len(g),n)) for n in [5,4]]
    s=Spec('none')
    for j in range(2):
        z,w=design(d,j,s)
        for f in range(5):
            tr=d['dev']&(g!=f);va=valid&(g==f)
            aux=np.full((len(g),4),np.nan)
            model=old_fit(z,w,d['F'][j],j,s,d['pop'],d['Y'][:,j],tr,d['m'],aux,d['Y'][:,1] if j==0 else None)
            raw[j][va]=old_infer(z[va],d['F'][j,va],model,s)
    return predict([x[valid] for x in raw],d['m'],.65,.5,.5)

def loss(P,y):
    error=P-y
    hard=np.isfinite(y[:,1])
    a=error[:, :,0];b=error[:,hard,1];g=b-a[:,hard]
    def cost(t,tol):
        return (abs(t)+.18*t*t+.31*np.log1p((t/tol)**2)).mean(1)
    return (cost(a,np.where(y[:,0]<25,.3,.2))+cost(b,np.where(y[hard,1]<25,.3,.2))+
            .82*(abs(g)+.18*g*g).mean(1)+.5*abs(g.mean(1))+.18*abs(a.mean(1))+
            .18*abs(b.mean(1))+.20*np.maximum(P[:,hard,0]-P[:,hard,1],0).mean(1))
def combine(raw,m,r,weights):
    e,h,p,t=weights
    return (1.-t)*predict(raw,m,e,h,p)+t*r
def choose(raw,m,r,y):
    a,b=raw
    params=np.array(list(product([.6,.8,1.],[.25,.5,.75,1.],[0.,.15,.3,.45,.6],[0.,.1,.2,.3,.4])))
    e,h,p,t=params.T[:,:,None]
    easy=(1.-e)*a[:,0]+e*stars(a[:,1],m)
    hard=(1.-h)*b[:,0]+h*stars(b[:,1],m)
    adv=(1.-h)*b[:,2]+h*stars(b[:,3],m)-a[:,4]
    P=np.stack([(1.-p)*easy+p*adv,hard],axis=2)
    P=(1.-t[:,:,None])*P+t[:,:,None]*r
    costs=loss(P,y);i=int(np.argmin(costs))
    assert np.isfinite(costs).all()
    return params[i].tolist(),P[i]
def describe(id_,round_no,s,weights,P,y):
    return dict(id=id_,round=round_no,params=asdict(s),weights=weights,
                loss=float(loss(P[None],y)[0]),metrics=list(map(float,metric(P,y))))
def archive(rows):
    head=['id','round','loss',*asdict(Trial()),'easy_ability','hard_ability','gap_share','R_share',*METRICS]
    def line(t):
        return [t['id'],t['round'],round(t['loss'],8),*asdict(Trial(**t['params'])).values(),
                *t['weights'],*t['metrics']]
    save('trials.tsv',head,[line(t) for t in rows])
    record=[];winner=rows[0]
    for ix in range(rows[-1]['round']+1):
        trial=min((r for r in rows if r['round']==ix),key=lambda t:t['loss'])
        if trial['loss']<winner['loss']:winner=trial
        record.append([ix,trial['id'],round(trial['loss'],8),winner['id'],round(winner['loss'],8),*winner['metrics']])
    save('rounds.tsv',['round','best_new','new_loss','incumbent','best_loss',*METRICS],record)
def search(d,X,requested,cache):
    y=d['Y'][np.isfinite(d['Y'][:,0])];m=d['m']
    key=data_hash([HERE/'model.py',HERE/'batch.py',HERE/'common.py','s_inputs.npz',*[auxpath(0,k) for k in range(5)]])
    cache.mkdir(parents=True,exist_ok=True);path=cache/(key+'.json')
    rows=json.loads(path.read_text()) if path.exists() else []
    r=reference(d,0)
    if not rows:
        base=combine(cross(d,X,Trial(),0),m,r,BASE_BLEND)
        rows=[describe('S',0,Trial(),BASE_BLEND,base,y)]
        assert abs(rows[0]['metrics'][1]-.92956)<.00001 and abs(rows[0]['metrics'][7]-.80458)<.00001
        dump(path,rows)
    ids={r0['id'] for r0 in rows}
    for n in range(1,requested+1):
        history=[x for x in rows if 0<x['round']<n]
        for k,s in enumerate(propose(n,history)):
            name=f'T{n:02d}_{k:02d}'
            if name in ids:
                assert rows[1+(n-1)*WIDTH+k]['params']==asdict(s)
                continue
            assert all(r0['params']!=asdict(s) for r0 in rows)
            weights,P=choose(cross(d,X,s,0),m,r,y)
            rows.append(describe(name,n,s,weights,P,y))
            dump(path,rows)
        current=rows[:1+n*WIDTH]
        archive(current)
        top=min(current,key=lambda t:t['loss'])
        print('round',n,'winner',top['id'],round(top['loss'],6),top['metrics'][1::6],flush=True)
    return rows[:1+requested*WIDTH]

def confirm(d,X,rows):
    # Take winners from distinct rounds. Refit on three different family partitions.
    y=d['Y'][np.isfinite(d['Y'][:,0])]
    shortlist=[rows[0]]
    for t in sorted(rows[1:],key=lambda t:t['loss']):
        if t['round'] not in {r['round'] for r in shortlist}:shortlist.append(t)
        if len(shortlist)==7:break
    checks=[]
    for repeat in [1,2,3]:
        r=reference(d,repeat)
        for item in shortlist:
            pred=combine(cross(d,X,Trial(**item['params']),repeat),d['m'],r,item['weights'])
            value=describe(item['id'],repeat,Trial(**item['params']),item['weights'],pred,y)
            checks.append([repeat,item['id'],value['loss'],*value['metrics']])
        save('confirmation.tsv',['repeat','id','loss',*METRICS],checks)
        print('confirmation',repeat,flush=True)
    def results(t):
        return np.array([row[2:] for row in checks if row[1]==t['id']])
    base=results(shortlist[0])
    candidates=[]
    for t in shortlist:
        v=results(t)
        # Require a lower combined loss on at least two repeats and improvements
        # on both lamp MAEs without increasing gap MAE on average.
        if t['id']=='S' or ((v[:,0]<base[:,0]).sum()>=2 and (v.mean(0)[[0,2,8,14]]<=base.mean(0)[[0,2,8,14]]).all()):
            candidates.append(t)
    choice=min(candidates,key=lambda t:results(t)[:,0].mean())
    dump(OUT/'choice.json',choice)
    print('fixed',choice['id'],results(choice)[:,0].mean(),flush=True)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rounds',type=int,default=ROUNDS)
    parser.add_argument('--cache',type=Path,default=Path('t_checkpoints'))
    parser.add_argument('--search-only',action='store_true')
    opts=parser.parse_args()
    if opts.rounds<2:parser.error('use at least two rounds')
    d=load();X=init(d)
    rows=search(d,X,opts.rounds,opts.cache)
    if not opts.search_only:confirm(d,X,rows)
if __name__=='__main__':main()
