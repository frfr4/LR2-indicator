"""Validate lamp probabilities against the same best records as R, grouped only."""
from players_fit import joined,expit
from training import *
def main():
    d=load()
    u,i,v=joined(d)
    table=read_table(OUT/'charts-v53s.tsv.gz')
    assert np.array_equal(table[d['T'],0],d['md'])
    new=table[d['T'],13:11:-1].astype(float)
    effort=d['hand'][:,:,:,1,8]
    spread=(np.ptp(effort,axis=1)/effort.mean(1)).mean(1)
    rows=[]
    prev=json.loads((R/'results/players.json').read_text())
    for j,lamp in enumerate(['easy','hard']):
        with np.load('s_skill_'+lamp+'.npz') as p:
            use=~d['dev'][i]&np.isfinite(d['Y'][i,j])&(p['count'][u]>=8)
            uu,ii,y=u[use],i[use],v[use]>=(2+2*j)
            a=p['a'][ii];x=p['x'][uu];b=p['b']
        assert len(ii)==prev[lamp]['records']
        top=np.quantile(spread[d['dev']],.75)
        near=abs(stars(x,d['m'])-d['Y'][ii,j])<=1.
        high=spread[ii]>=top
        err=np.stack([(expit(a*(x-target[ii]))-y)**2 for target in
            (latent(d['R'][:,j],d['m']),latent(new[:,j],d['m']),b)])
        assert round(err[0].mean(),7)==prev[lamp]['brier']['R']
        for label,mask in [('all',np.ones(len(y),bool)),('near',near),('high_spread',high),
                          ('lower_spread',~high),('near_high',near&high),('near_lower',near&~high)]:
            n=np.bincount(ii[mask])
            def chart(e):
                weight=np.bincount(ii[mask],weights=e[mask])
                return (weight[n>0]/n[n>0]).mean()
            rows.append([lamp,label,len(np.unique(uu[mask])),sum(n>0),mask.sum(),round(y[mask].mean(),6),
                      *np.round(err[:,mask].mean(1),7),*np.round([chart(e) for e in err],7)])
            print(*rows[-1])
    write('players.tsv',['lamp','group','players','charts','records','observed','R_brier','S_brier',
        'reference_brier','R_chart_mean','S_chart_mean','reference_chart_mean'],rows)
if __name__=='__main__':main()
