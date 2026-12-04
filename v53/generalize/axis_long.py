"""Refit robust motion costs, sharing statistical support across related movements."""
from longrun import *
import radar as radar_study
from radar import trainset,panels,PRIMARY,roles,summarize
from scipy.optimize import nnls
from functools import lru_cache

def proposal(rng,n,k,best):
    def fresh():
        return dict(moment=int(rng.integers(4)),order=int(rng.choice([1,2,4,8])),
            power=rng.uniform(.5,1.4),reg=10**rng.uniform(.8,4.2),penalty=10**rng.uniform(-1.,2.),
            delta=rng.uniform(5.,120.),sharing=int(rng.integers(4)),cross=rng.uniform())
    trial=fresh()
    if best and k<2:
        p=best[0 if k==0 else int(rng.integers(len(best)))]['params']
        for key in trial:
            if rng.uniform()<.17:continue
            if key in ('moment','order','sharing'):trial[key]=p[key]
            elif key in ('power','cross'):trial[key]=.86*p[key]+.14*trial[key]
            else:trial[key]=np.exp(.82*np.log(p[key])+.18*np.log(trial[key]))
    return trial

@lru_cache(None)
def work(moment,order):
    h=D['hand'][:,:,:,moment].mean(2)
    h=np.mean(h**order,axis=1)**(1./order)
    return np.stack([h[:,0],h[:,2]+h[:,3]+h[:,4],h[:,2]+h[:,6],X[:,3]/500.,
             X[:,4]/500.,h[:,9],h[:,7],X[:,7]/500.],axis=1)

def basis(p):
    w=work(p['moment'],p['order']);other=w.copy()
    other[:,3:5]=w[:,4:2:-1]
    coupled=w+p['cross']*(other-w)
    return np.stack([X,X*np.log1p(w),np.sqrt(X)*coupled**p['power']],axis=2)

def fit_group(A,tr,p):
    lead=X.argmax(1)
    group=np.array([[0,1,2,3,4,5,6,7],[0,1,2,3,3,5,6,7],
                    [0,0,0,1,1,2,3,4],[0]*8][p['sharing']])
    prices=np.zeros((8,3));prices[:,0]=1.
    penalty=np.diag(np.sqrt(p['reg']*np.array([1.,p['penalty'],p['penalty']])))
    for j in np.unique(group):
        sel=tr&(group[lead]==j)
        if not sel.any():continue
        a=A[sel,lead[sel]];y=Y[sel]
        norm=np.sqrt((a*a).mean(0));norm[norm==0.]=1.
        a=a/norm;w=np.ones(len(a));prior=penalty[:,0]*norm[0]
        for _ in range(5):
            coef=nnls(np.concatenate([a*w[:,None],penalty]),np.concatenate([y*w,prior]))[0]
            w=np.hypot(1.,(a@coef-y)/p['delta'])**(-.5)
        prices[group==j]=coef/norm
    assert (prices>=0).all() and (prices[:,0]>0).all()
    return prices

def score(z,mask):
    e=abs(z[mask].max(1)-Y[mask]);lead=X[mask].argmax(1)
    changed=(lead!=z[mask].argmax(1)).mean()
    mae=e.mean();median,p90=np.quantile(e,[.5,.9])
    jack=e[lead==3].mean();chord=e[lead==4].mean()
    return [mae+.30*median+.18*p90+.12*(jack+chord)+8.*changed,mae,median,p90,jack,chord,changed]
def evaluate(p,rep=0):
    A=basis(p);z=X.copy();g=folds(D,rep)
    for f in range(5):
        tr=DEV&(g!=f);va=DEV&(g==f)
        z[va]=(A[va]*fit_group(A,tr,p)).sum(2)
    return score(z,DEV)
def main():
    global D,X,Y,DEV
    D=load();study,ids,solo,DEV,Y=trainset(D);X=D['radar']
    for rep in range(4):
        g=folds(D,rep)
        for f in range(5):assert not set(D['family'][DEV&(g!=f)])&set(D['family'][DEV&(g==f)])
    fields=['loss','mae','median','p90','jack','chord','changed']
    best=evolve('axis',[BASE/'axis_long.py',BASE/'radar.py',S/'radar_s.py',T/'axes.py'],proposal,evaluate,fields)
    check=[];base=score(X,DEV)
    for r in best:
        vals=np.array([evaluate(r['params'],rep) for rep in [1,2,3]])
        r['avg']=vals.mean(0).tolist()
        check.extend([[r['n'],r['k'],i+1,*line] for i,line in enumerate(vals)])
    save('axis_confirm.tsv',['round','candidate','split',*fields],check)
    passing=[r for r in best if all(r['avg'][k]<base[k] for k in (0,1,2,4,5))]
    choice=min(passing or best,key=lambda r:r['avg'][0])
    A=basis(choice['params']);price=fit_group(A,DEV,choice['params'])
    z=np.round((A*price).sum(2),2)
    panel=panels(study)[0][ids];reserved=np.isfinite(study.hard[ids])&~DEV
    test=[];parts=[]
    for name,arr in [('S',X),('axis2000',z)]:
        six=arr[:,PRIMARY];top=six.argmax(1)
        data=np.zeros((len(study.keys),6));data[ids]=six
        user=roles(study,data)['winner']
        table=int(study.tags[ids][solo[ids],top[solo[ids]]].sum())
        returns=int(np.isin(top[panel],[3,4]).sum())
        test.append([name,*score(arr,reserved),user,table,returns])
        hard=study.hard[ids]
        for group,mask in [('low',hard<6),('upper',hard>=24),*[(v,X.argmax(1)==i) for i,v in enumerate(
                 ['NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOFLAN'])]]:
            if (reserved&mask).any():parts.append([name,group,*summarize(arr,Y,reserved&mask)])
    save('axis_final.tsv',['model',*fields,'review','specialist','returns'],test)
    save('axis_groups.tsv',['model','group','n','mae','median','p90','gt100'],parts)
    accept=bool(passing) and all(test[1][i]<test[0][i] for i in (2,3,5,6)) and all(a>=b for a,b in zip(test[1][-3:],test[0][-3:]))
    dump(ROOT/'axis_final.json',dict(choice=choice,baseline=base,qualified=accept,beta=price.tolist()))
    print(test,accept)
if __name__=='__main__':main()
