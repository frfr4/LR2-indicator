"""Paired development comparisons under identical S hyperparameters and mixture."""
from fit_s import *
from select_s import criterion
def main():
    d=load();dev=d['dev'];m=d['m'];y=d['Y'][dev];fold=d['fold'][dev]
    def cv(name,blend):
        with np.load('s_cv_'+name+'.npz') as raw:return predict([raw['e'][dev],raw['h'][dev]],m,*blend)
    r=cv('R',(.65,.5,.5));s=cv('robust1',BLEND)
    vals=d['hand'][:,:,:,1,8]
    span=(np.ptp(vals,axis=1)/vals.mean(1)).mean(1)[dev]
    high=span>=np.quantile(span,.75)
    rows=[]
    def record(name,p):
        for label,sel in [('all',np.ones(len(fold),bool)),('high',high),('lower',~high),
                          *[(f'fold_{f}',fold==f) for f in range(5)]]:
            rows.append([name,label,round(criterion(p[sel],y[sel]),6),*metric(p[sel],y[sel])])
            if label=='all':print(*rows[-1],flush=True)
    record('R',r)
    for name,spec in [('no_hand',replace(MODEL,view='none')),('original',replace(MODEL,view='original')),
                      ('mean',replace(MODEL,view='mean')),('no_sequence',replace(MODEL,extras=0.)),
                      ('no_aux',replace(MODEL,aux=0.))]:
        pred=predict([x[dev] for x in cross(d,spec)],m,*BLEND)
        record(name,.2*r+.8*pred)
    z=.2*r+.8*s
    record('S',z)
    # Exploratory residual diagnostics. Other folds share training data,
    # so this is not nested validation. No correction enters the game.
    for c in ['mean','median','linear']:
        v=z.copy()
        for k in range(5):
            ref=fold!=k
            if c=='linear':
                for j in [0,1]:
                    good=ref&np.isfinite(y[:,j])
                    fit=np.polyfit(z[good,j],y[good,j],1)
                    v[~ref,j]=np.polyval(fit,z[~ref,j])
            else:v[~ref]-=getattr(np,'nan'+c)(z[ref]-y[ref],axis=0)
        record('post_'+c,v)
    write('controlled.tsv',['model','subset','loss',*METRICS],rows)
if __name__=='__main__':main()
