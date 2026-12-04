"""Rank tests using the same players on two held-out charts, no option labels."""
from training import *
from players_fit import joined

def main():
    d=load();u,i,v=joined(d);md=d['md']
    tab=read_table(OUT/'charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(tab[:,0],md)
    new=tab[:,13:11:-1].astype(float)
    eff=d['hand'][:,:,:,1,8];s=(np.ptp(eff,axis=1)/eff.mean(1)).mean(1)
    high=s>=np.quantile(s[d['dev']],.75)
    results=[]
    for j,lamp in enumerate(['easy','hard']):
        sel=np.flatnonzero(~d['dev']&np.isfinite(d['Y'][:,j]))
        pos=np.full(len(md),-1);pos[sel]=np.arange(len(sel))
        ok=pos[i]>=0
        grid=np.zeros((len(sel),u.max()+1),np.uint8)
        grid[pos[i[ok]],u[ok]]=v[ok]
        assert np.count_nonzero(grid)==ok.sum()
        played=(grid>0).astype('f')
        passed=(grid>=2+2*j).astype('f')
        common=played@played.T
        one=passed@(played-passed).T
        a,b=np.triu_indices(len(sel),k=1)
        shared=common[a,b];left=one[a,b];right=one[b,a]
        x,y=sel[a],sel[b]
        delta=left-right
        distinct=d['family'][x]!=d['family'][y]
        near=abs(d['Y'][x,j]-d['Y'][y,j])<=1.
        sensitive=high[x]|high[y]
        for threshold in [50,100,250,500]:
            good=distinct&(shared>=threshold)&(left+right>=10)&(delta!=0)
            for name,mask in [('all',good),('within_one',good&near),('high_spread',good&sensitive),
                              ('near_high',good&sensitive&near),('near_lower',good&~sensitive&near)]:
                row=[lamp,threshold,name,mask.sum()]
                for z in [d['R'],new,d['Y']]:
                    direction=delta[mask]*(z[y[mask],j]-z[x[mask],j])
                    row.extend([sum(direction>0),sum(direction==0),round(np.mean(direction>0),6)])
                results.append(row)
                if threshold==100:print(*row)
    write('pairs.tsv',['lamp','shared_ge','group','n',*[label+'_'+k for label in ['R','S','reference']
        for k in ('agree','tie','fraction')]],results)
if __name__=='__main__':main()
