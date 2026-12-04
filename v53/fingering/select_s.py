"""Close the search on development data before opening reserved charts."""
from search import *
from dataclasses import replace
BASE=Spec('physical',.13,.028,.55,.75,extras=.70)
def grid():
    for title,v in [('no_hand',replace(BASE,view='none')),('fixed',replace(BASE,view='original')),
        ('no_sequence',replace(BASE,extras=0.)),('no_aux',replace(BASE,aux=0.)),('chosen_family',BASE)]:
        yield title,v
    for j,r in enumerate([.06,.18,.35]):
        for a in [.35,1.]:
            yield f'depth{j}_{a}',replace(BASE,gamma=r,ridge=r*r+.01,aux=a)
    for i,r in enumerate([.4,.8,1.4,0.]):
        yield f'robust{i}',replace(BASE,robust=r)
    for i,u in enumerate([.2,.5,1.,1.5,2.5]):
        yield f'support{i}',replace(BASE,aux=u)

def criterion(p,y):
    # Smooth near-hit loss in units of the requested tolerances. Only for
    # model selection. Raw predictions are never altered by cutoffs.
    e=p-y
    a=abs(e);tol=np.where(y<25,.30,.20)
    scores=np.nanmean(a+.24*e**2+.38*np.log1p((e/tol)**2),axis=0)
    g=np.diff(e,axis=1)
    return float(scores.sum()+.65*np.nanmean(abs(g)+.24*g*g))
def mix():
    d=load();tr=d['dev'];y=d['Y'][tr];m=d['m']
    result=[]
    for name,s in grid():
        with np.load('s_cv_'+name+'.npz') as z:raw=z['e'][tr],z['h'][tr]
        for e in (.35,.50,.65,.80,1.):
            for h in (.25,.4,.5,.65,.8):
                for share in (0.,.15,.3,.45,.60):
                    p=predict(raw,m,e,h,share)
                    result.append([name,e,h,share,round(criterion(p,y),6),*metric(p,y)])
    result.sort(key=lambda r:r[4])
    write('weights.tsv.gz',['model','easy_ability','hard_ability','paired_share','objective',*METRICS],result)
    print('Best by objective',result[0])
    for name,_ in grid():print(*next(r for r in result if r[0]==name))
if __name__=='__main__':
    evaluate(load(),grid(),'ablation.tsv')
    mix()
