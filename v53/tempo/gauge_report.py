"""Score the complete catalog and report failures, including provisional estimates."""
from fit_gauge import *
def write(name,cols,rows):
    import io
    dst=io.StringIO()
    csv.writer(dst,delimiter='\t',lineterminator='\n').writerows([cols,*rows])
    data=dst.getvalue().encode()
    (OUT/name).write_bytes(gzip.compress(data,mtime=0) if name.endswith('.gz') else data)
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    def load(path):
        with gzip.open(path,'rt') as f:rows=[s.split() for s in f]
        assert [r[0] for r in rows]==list(md)
        return rows
    P=load(HERE.parent/'cadence/results/charts-v53p.tsv.gz')
    Q=load(OUT/'charts-v53q.tsv.gz')
    est=lambda rows:np.array([[row[13],row[12]] for row in rows],float)
    p,q=est(P),est(Q)
    nt=[s.split() for s in Path('nativeq.tsv').read_text().splitlines()]
    assert [r[0] for r in nt]==list(md[timed])
    a=np.loadtxt('fit.tsv',usecols=[1,2,3,4])
    native=np.array([r[1:] for r in nt],float)
    diff=abs(a[timed,:2]-native)
    assert diff.max()<1.e-7 and np.array_equal(np.round(native,2),q[timed])
    print('Native difference',diff.max())
    for i,(o,r) in enumerate(zip(P,Q)):
        assert o[:4]==r[:4] and o[6:12]==r[6:12] and o[-1]==r[-1]
        if not timed[i]:assert o[1:9]==r[1:9] and r[-1]=='summary'
        if L[i,34]<50:assert r[13]=='-1.00'
    n,t,nom,poor=L[:,[30,34,35,36]].T
    detail=[]
    for i,k in enumerate(md):
        detail.append([k,c.titles[i],c.split[i],int(train[i]),Q[i][-1],int(timed[i]),int(n[i]),int(t[i]),int(nom[i]),
            round(1.2*t[i]/n[i],6),round(max(0.,1-t[i]/nom[i])*100.,5),round(poor[i],5),int(L[i,281]),
            *np.round(a[i,2:],4),*p[i],*q[i],*[v if np.isfinite(v) else 'NA' for v in Y[i]]])
    write('lamps.tsv.gz',['md5','title','split','development_eligible','source','timing','heads','TOTAL','default','gain','raw_low_rec_pct','hard_poor','budget','neutral_easy','neutral_hard','P_easy','P_hard','Q_easy','Q_hard','reference_easy','reference_hard'],detail)
    write('focus.tsv',['md5','title','split','development_eligible','source','timing','heads','TOTAL','default','gain','raw_low_rec_pct','hard_poor','budget','neutral_easy','neutral_hard','P_easy','P_hard','Q_easy','Q_hard','reference_easy','reference_hard'],
          [detail[list(md).index(r['md5'])] for r in csv.DictReader((OUT/'examples.tsv').open(),delimiter='\t')])
    output=[]
    low=1.-t/nom
    for j,lamp in enumerate(['easy','hard']):
        known=np.isfinite(Y[:,j]);y=Y[:,j]
        assert np.all(timed[known])
        groups=[('all',known),('outside',~train),('development',train),('outside_complete',~train&np.array([r[-1]=='timed' for r in Q])),
            ('outside_low_rec',~train&(low>0)),('outside_deficit_gt20pct',~train&(low>.2)),('outside_poor_gt10',~train&(poor>10)),
            ('outside_1_3',~train&(y>=1)&(y<4)),('outside_below25',~train&(y<25)),
            ('outside_25_to_28',~train&(y>=25)&(y<=28)),('outside_above28',~train&(y>28)),
            ('outside_normal_or_surplus',~train&(low<=0))]
        for h in range(-2,30):groups.append((f'outside_{h}',~train&(y>=h)&(y<h+1)))
        for name,subset in groups:
            use=known&subset
            if not use.any():continue
            def summary(z):
                error=np.abs(np.rint(100*z[use,j])-np.rint(100*y[use]))
                ok=error<np.where(y[use]<25,30,20)
                return [*np.round([error.mean()/100,*np.quantile(error,[.5,.90,1.])/100],4),sum(ok&(y[use]<=28))]
            output.append([lamp,name,sum(use),sum(use&(y<=28)),*summary(p),*summary(q)])
    write('lamp_errors.tsv',['lamp','sample','n','strict_eligible',*[s+'_'+k for s in 'PQ' for k in ['MAE','MedAE','p90','worst','strict']]],output)
    with gzip.open(HERE.parent/'risk/results/matched-players.tsv.gz','rt') as src:data=list(csv.DictReader(src,delimiter='\t'))
    index={k:i for i,k in enumerate(md)}
    groups={}
    for r in data:
        if float(r['cost_factor'])!=1.5:continue
        i,h=index[r['costly']],index[r['comparison']]
        j=int(r['lamp']=='hard')
        gap=int(r['comparison_only_clear'])-int(r['costly_only_clear'])
        if not gap:continue
        for label,keep in [('all',True),('both_timed',timed[i]&timed[h]),('both_outside',not train[i] and not train[h])]:
            if keep:groups.setdefault((r['lamp'],r['population'],label),[]).append([gap*(v[i,j]-v[h,j]) for v in [p,q]])
    write('cost_pairs.tsv',['lamp','population','sample','n','P_agree','Q_agree','P_tie','Q_tie'],
        [[*k,len(v),*(np.array(v)>0).sum(0),*(np.array(v)==0).sum(0)] for k,v in groups.items()])
if __name__=='__main__':main()
