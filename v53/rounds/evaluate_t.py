"""Compare the frozen native catalog with S. These results never enter the search."""
from common import *
from players_fit import joined,expit
from report_s import read,groups
from training import latent,stars
def tables(d, candidate=OUT/'charts-v53t.tsv.gz'):
    ans=[]
    for path in [S/'results/charts-v53s.tsv.gz',candidate]:
        a=read_table(path)[d['T']]
        assert np.array_equal(a[:,0],d['md'])
        ans.append(a[:,13:11:-1].astype(float))
    return ans
def report(d,prev,new,spread,tag='T',write=save):
    meta={row['md5']:row for row in read(HERE.parent/'cadence/results/all.tsv.gz')}
    Y=d['Y'];dev=d['dev'];rows=[];unc=[];bad=[]
    rng=np.random.default_rng(53020)
    for j,lamp in enumerate(['EASY','HARD','HARD-EASY']):
        def col(a):
            q=np.rint(a*100)
            return (q[:,j] if j<2 else q[:,1]-q[:,0])/100
        target=col(Y);band=target if j<2 else Y[:,1]
        outside=~dev&np.isfinite(target)
        g=groups(d,spread,meta)+[(f'stars_{a}_to_{b}',(band>=a)&(band<b))
            for a,b in [(1,4),(1,6),(6,15),(15,24),(24,np.inf),(25,np.inf),*[(i,i+1) for i in range(1,30)]]]
        err=[np.round(abs(col(a)-target),2) for a in [prev,new]]
        for key,group in g:
            take=outside&group
            if not take.any():continue
            def stats(e):
                x=e[take];t=target[take]
                return [*np.round([x.mean(),np.median(x),np.quantile(x,.9),np.sqrt(np.mean(x*x)),x.max()],5),
                        sum((x<np.where(t<25,.30,.20))&(t<=28)) if j<2 else 'NA']
            rows.append([lamp,key,take.sum(),*stats(err[0]),*stats(err[1]),
                         sum(take&(err[0]>err[1])),sum(take&(err[0]<err[1]))])
        fam,inv=np.unique(d['family'][outside],return_inverse=True)
        delta=np.bincount(inv,weights=(err[1]-err[0])[outside]);n=np.bincount(inv)
        sample=rng.integers(0,len(fam),size=(5000,len(fam)))
        change=delta[sample].sum(1)/n[sample].sum(1)
        unc.append([lamp,sum(n),len(n),*np.round([delta.sum()/n.sum(),*np.quantile(change,[.025,.975]),
            target[outside].mean(),col(prev)[outside].mean(),col(new)[outside].mean()],5)])
        for key,values in [('largest',err[1]),('regressions',err[1]-err[0])]:
            for i in sorted(np.flatnonzero(outside),key=lambda i:-values[i])[:20]:
                bad.append([lamp,key,d['md'][i],d['titles'][i],target[i],col(prev)[i],col(new)[i],err[0][i],err[1][i]])
    write('lamp_errors.tsv',['lamp','outside_group','n',*[m+'_'+x for m in ['S',tag] for x in
            ['mae','median','p90','rmse','max','strict']],'better','worse'],rows)
    write('uncertainty.tsv',['lamp','n','families','delta_MAE','family_p025','family_p975','reference_mean','S_mean',tag+'_mean'],unc)
    write('worst.tsv',['lamp','rank_by','md5','title','reference','S',tag,'S_abs',tag+'_abs'],bad)
    def format_row(i):
        return [d['md'][i],d['titles'][i],int(dev[i]),round(100*spread[i],4),*prev[i],*new[i],
               *[v if np.isfinite(v) else 'NA' for v in Y[i]]]
    head=['md5','title','development','layout_span_pct','S_easy','S_hard',tag+'_easy',tag+'_hard','reference_easy','reference_hard']
    write('lamps.tsv.gz',head,[format_row(i) for i in range(len(dev))])
    write('inversions.tsv',head,[format_row(i) for i in np.flatnonzero(new[:,0]>new[:,1])])
    index={key:i for i,key in enumerate(d['md'])}
    for subset in ['examples','field-notes','neighbours']:
        write(subset+'.tsv',head,[format_row(index[r['md5']]) for r in read(S/'results'/(subset+'.tsv'))])
def players(d,prev,new,spread,tag='T',write=save):
    u,i,v=joined(d);rows=[];pairs=[]
    high=spread>=np.quantile(spread[d['dev']],.75)
    baseline=read(S/'results/players.tsv')
    for j,lamp in enumerate(['easy','hard']):
        with np.load('s_skill_'+lamp+'.npz') as p:
            use=~d['dev'][i]&np.isfinite(d['Y'][i,j])&(p['count'][u]>=8)
            uu,ii,y=u[use],i[use],v[use]>=(2+2*j)
            a=p['a'][ii];x=p['x'][uu];b=p['b']
        near=abs(stars(x,d['m'])-d['Y'][ii,j])<=1.
        err=np.stack([(expit(a*(x-target[ii]))-y)**2 for target in
            (latent(prev[:,j],d['m']),latent(new[:,j],d['m']),b)])
        for label,mask in [('all',np.ones(len(y),bool)),('near',near),('high_spread',high[ii]),
                          ('lower_spread',~high[ii]),('near_high',near&high[ii]),('near_lower',near&~high[ii])]:
            n=np.bincount(ii[mask])
            def chart(e):
                weight=np.bincount(ii[mask],weights=e[mask])
                return (weight[n>0]/n[n>0]).mean()
            data=[lamp,label,len(np.unique(uu[mask])),sum(n>0),mask.sum(),round(y[mask].mean(),6),
                      *np.round(err[:,mask].mean(1),7),*np.round([chart(e) for e in err],7)]
            old=next(t for t in baseline if t['lamp']==lamp and t['group']==label)
            assert float(old['S_brier'])==data[6] and int(old['records'])==data[4]
            rows.append(data)
        sel=np.flatnonzero(~d['dev']&np.isfinite(d['Y'][:,j]))
        pos=np.full(len(new),-1);pos[sel]=np.arange(len(sel))
        ok=pos[i]>=0
        grid=np.zeros((len(sel),int(u.max())+1),np.uint8)
        grid[pos[i[ok]],u[ok]]=v[ok]
        assert np.count_nonzero(grid)==ok.sum()
        played=(grid>0).astype('f');passed=(grid>=2+2*j).astype('f')
        common=played@played.T;one=passed@(played-passed).T
        a,b=np.triu_indices(len(sel),k=1)
        shared=common[a,b];left=one[a,b];right=one[b,a]
        x,y=sel[a],sel[b]
        delta=left-right
        distinct=d['family'][x]!=d['family'][y]
        near=abs(d['Y'][x,j]-d['Y'][y,j])<=1.
        sensitive=high[x]|high[y]
        for threshold in [50,100,250,500]:
            good=distinct&(shared>=threshold)&(left+right>=10)&(delta!=0)
            for label,mask in [('all',good),('within_one',good&near),('high_spread',good&sensitive),
                              ('near_high',good&sensitive&near),('near_lower',good&~sensitive&near)]:
                row=[lamp,threshold,label,mask.sum()]
                for z in [prev,new,d['Y']]:
                    direction=delta[mask]*(z[y[mask],j]-z[x[mask],j])
                    row.extend([sum(direction>0),sum(direction==0),round(np.mean(direction>0),6)])
                pairs.append(row)
    write('players.tsv',['lamp','group','players','charts','records','observed','S_brier',tag+'_brier',
        'reference_brier','S_chart_mean',tag+'_chart_mean','reference_chart_mean'],rows)
    write('pairs.tsv',['lamp','shared_ge','group','n',*[label+'_'+k for label in ['S',tag,'reference']
        for k in ('agree','tie','fraction')]],pairs)
def main():
    d=load();a,b=tables(d)
    h=d['hand'][:,:,:,1,8];spread=(np.ptp(h,axis=1)/h.mean(1)).mean(1)
    report(d,a,b,spread);players(d,a,b,spread)
if __name__=='__main__':main()
