"""Post-freeze check on other held families that lack public lamp difficulties."""
from common import *
from players_fit import borrowed,joined,expit
from training import latent
from evaluate_t import tables

def evaluate(d,s,t,tag='T',write=save):
    u,i,v=joined(d);records=[];labels=[]
    for j,lamp in enumerate(['easy','hard']):
        with np.load('s_skill_'+lamp+'.npz') as f:x,n=f['x'],f['count']
        who=~d['dev']&~np.isfinite(d['Y'][:,j])
        passed=v>=(2+2*j)
        pred,count,ok,slope,info=borrowed(d,u,i,passed,who,x,n)
        use=who&np.isfinite(pred)
        assert not set(d['family'][use])&set(d['family'][d['dev']])
        labels.append(pred)
        # A single train-only discrimination is used for both models, including
        # sparse charts. No target chart's pass rate selects its slope.
        with np.load('s_aux_-1.npz') as a:
            b=a[lamp];scale=np.median(b[np.isfinite(b[:,0]),3])
        mask=who[i]&(n[u]>=8)
        ii,uu,y=i[mask],u[mask],passed[mask]
        def scores(z):
            p=expit(scale*(x[uu]-latent(z[:,j],d['m'])[ii]))
            e=(p-y)**2;cnt=np.bincount(ii);by=np.bincount(ii,weights=e)
            err=abs(z[use,j]-pred[use])
            return [*np.round([e.mean(),(by[cnt>0]/cnt[cnt>0]).mean()],7),
                    *np.round([err.mean(),np.median(err),np.quantile(err,.9)],5)]
        records.append([lamp,who.sum(),len(np.unique(ii)),len(ii),len(np.unique(uu)),round(scale,5),use.sum(),
                        len(np.unique(d['family'][use])),*scores(s),*scores(t)])
    write('unrated.tsv',['lamp','outside_unrated','observed_charts','records','players','common_slope','proxy_n','proxy_families',
        *[m+'_'+k for m in ['S',tag] for k in ['brier','chart_brier','proxy_mae','proxy_median','proxy_p90']]],records)
    y=np.stack(labels,axis=1);use=np.isfinite(y).all(1)
    def gap(a):return np.diff(a[use],axis=1)[:,0]
    vals=[]
    for m,a in [('S',s),(tag,t)]:
        err=abs(gap(a)-gap(y))
        vals.append([m,use.sum(),*np.round([gap(y).mean(),gap(a).mean(),err.mean(),np.median(err)],5)])
    write('unrated_gap.tsv',['model','n','proxy_mean','prediction_mean','mae','median'],vals)
def main():
    d=load()
    evaluate(d,*tables(d))
if __name__=='__main__':main()
