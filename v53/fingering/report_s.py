"""Report held family errors, per-placement exertion and a disjoint random panel."""
from training import *
from layout_controls import orders
devices=('kb','controller')
def read(path):
    with (gzip.open(path,'rt') if path.suffix=='.gz' else path.open()) as f:
        return list(csv.DictReader(f,delimiter='\t'))
def groups(d,spread,meta):
    Y=d['Y'];L=d['L']
    t,nom,poor=L[:,[34,35,36]].T
    t=np.where(t>=1,np.floor(t),nom)
    g=[('all',t>0),('low_rec',t<nom),('low_rec_ge30',t<=.7*nom),('normal_plus',t>=nom),
       ('poor_gt10',poor>10),('poor_10',poor==10),('high_spread',spread>=np.quantile(spread[d['dev']],.75))]
    for key,cuts in [('repeat_bpm16',[90,120,150,180,210]),('effective_keys_per_s',[10,15,20,25,30,35,40]),('oj',[0,3,6,8])]:
        x=np.array([float(meta[k][key] or 'nan') for k in d['md']])
        for a,b in zip([-np.inf,*cuts],[*cuts,np.inf]):g.append((f'{key}_{a}_to_{b}',(x>=a)&(x<b)))
    for name,v in [('NOTES',0),('TECH',1),('DELAY',2),('JACK',3),('CHORD',4),
                   ('STAMINA',5),('SCRATCH',6),('SOFLAN',7)]:g.append((name,d['radar'].argmax(1)==v))
    return g

def report(d,new,spread,meta):
    Y=d['Y'];dev=d['dev'];R0=d['R']
    data=[];unc=[];worst=[]
    rng=np.random.default_rng(53019)
    for j,kind in enumerate(['EASY','HARD','HARD-EASY']):
        def col(a):
            q=np.rint(100*a)
            return (q[:,j] if j<2 else q[:,1]-q[:,0])/100
        target=col(Y);band=target if j<2 else Y[:,1]
        e0,e1=[np.round(abs(col(z)-target),2) for z in [R0,new]]
        outside=~dev&np.isfinite(target)
        g=groups(d,spread,meta)+[(f'stars_{a}_to_{b}',(band>=a)&(band<b))
            for a,b in [(-np.inf,1),(1,6),(6,15),(15,24),(24,np.inf),(25,np.inf),*[(i,i+1) for i in range(1,30)]]]
        for name,group in g:
            use=outside&group
            if not use.any():continue
            def summary(e):
                a=e[use];y=target[use]
                return [*np.round([a.mean(),np.median(a),np.quantile(a,.9),np.sqrt(np.mean(a*a)),a.max()],5),
                    sum((a<np.where(y<25,.30,.20))&(y<=28)) if j<2 else 'NA']
            data.append([kind,name,sum(use),sum(use&(target<=28)) if j<2 else 'NA',*summary(e0),*summary(e1),
                         sum(use&(e1<e0)),sum(use&(e1>e0))])
        fam,idx=np.unique(d['family'][outside],return_inverse=True)
        numerator=np.bincount(idx,weights=(e1-e0)[outside]);n=np.bincount(idx)
        sample=rng.integers(0,len(fam),size=(5000,len(fam)))
        delta=numerator[sample].sum(1)/n[sample].sum(1)
        unc.append([kind,sum(n),len(n),*np.round([numerator.sum()/sum(n),*np.quantile(delta,[.025,.975])],5)])
        for label,vals in [('largest',e1),('regression',e1-e0)]:
            for i in sorted(np.flatnonzero(outside),key=lambda i:-vals[i])[:20]:
                worst.append([kind,label,d['md'][i],d['titles'][i],target[i],col(R0)[i],col(new)[i],e0[i],e1[i]])
    write('lamp_errors.tsv',['lamp','outside_group','n','strict_n',*[m+'_'+t for m in ['R','S'] for t in
           ['mae','median','p90','rmse','max','strict']],'better','worse'],data)
    write('uncertainty.tsv',['lamp','n','families','delta_MAE','family_p025','family_p975'],unc)
    write('worst.tsv',['lamp','rank_by','md5','title','reference','R','S','R_abs','S_abs'],worst)
    print(*[row for row in data if row[1] in ['all','low_rec','poor_gt10','stars_1_to_6','stars_24_to_inf']],sep='\n')
    print(*unc,sep='\n')

def main():
    d=load();md=d['md'];idof={k:i for i,k in enumerate(md)};hand=d['hand']
    tab=read_table(OUT/'charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(tab[:,0],md)
    new=tab[:,13:11:-1].astype(float)
    prior={r['md5']:r for r in read(R/'results/lamps.tsv.gz')}
    meta={r['md5']:r for r in read(HERE.parent/'cadence/results/all.tsv.gz')}
    a=hand[:,:,:,1,8]
    span=100*np.ptp(a,axis=1)/a.mean(1)
    rows=[];summ=[];examples={}
    measures=['rate','return','separate','pivot','turn','chord','skew','wheel','effort','endurance']
    for i,k in enumerate(md):
        for j,device in enumerate(devices):
            for h,order in enumerate(orders):
                x=hand[i,h,j]
                rows.append([k,device,order,*np.round([*x[1],*x[[0,2,3,4,5],8]],5)])
        p=prior[k]
        examples[k]=[k,p['title'],int(d['dev'][i]),p['heads'],p['TOTAL'],p['default'],p['low_rec_pct'],p['hard_poor'],
            meta[k]['repeat_bpm16'] or 'NA',meta[k]['effective_keys_per_s'] or 'NA',
            *np.round(a[i].T.flatten(),4),*np.round(span[i],4),*d['R'][i],*new[i],p['reference_easy'],p['reference_hard']]
        summ.append(examples[k])
    write('layouts.tsv.gz',['md5','device','order',*[x+'_fourth' for x in measures],
                           'effort_mean','effort_eighth','effort_max','effort_ending','effort_suffix'],rows)
    head=['md5','title','development','heads','TOTAL','default','low_rec_pct','hard_poor','repeat_bpm16','effective_keys_per_s',
        *[name+'_'+x for name in devices for x in orders],'kb_span_pct','controller_span_pct',
        'R_easy','R_hard','S_easy','S_hard','reference_easy','reference_hard']
    write('layout_summary.tsv.gz',head,summ)
    write('inversions.tsv',head,[r for r in summ if r[-4]>r[-3]])
    for name in ['examples','field-notes','neighbours']:
        old=read(R/('results/'+name+'.tsv'))
        extra={'examples':[],'field-notes':['reported_bpm'],'neighbours':['example','distance']}[name]
        write(name+'.tsv',extra+head,[[*[r[k] for k in extra],*examples[r['md5']]] for r in old if r['md5'] in examples])
    print('span median/p90/max',np.quantile(span,[.5,.9,1.],axis=0))
    report(d,new,span.mean(1),meta)
    panel=Path('s_panel.txt').read_text().split()
    assert len(set(panel))==len(panel)==48 and not set(panel)&set(orders)
    assert all(x[::-1]==y for x,y in zip(panel[::2],panel[1::2]))
    assert np.array_equal(np.loadtxt('s_reserve.tsv',usecols=0,dtype=str),md)
    b=np.loadtxt('s_reserve.tsv',usecols=range(1,97)).reshape(-1,48,2)
    assert np.isfinite(b).all() and b.min()>0.
    err=100*(a.mean(1)/b.mean(1)-1.)
    other=100*np.ptp(b,axis=1)/b.mean(1)
    print('absolute mean error % median/p90/max',np.quantile(abs(err),[.5,.9,1.],axis=0))
    print('reserve span median/p90/max',np.quantile(other,[.5,.9,1.],axis=0))
    write('reserve.tsv.gz',['md5','device','mean6','mean48','mean_delta_pct','span6_pct','span48_pct','low48','high48'],
        [[k,name,*np.round([a[i,:,j].mean(),b[i,:,j].mean(),err[i,j],span[i,j],other[i,j]],5),
          panel[b[i,:,j].argmin()],panel[b[i,:,j].argmax()]] for i,k in enumerate(md) for j,name in enumerate(devices)])
    write('panel.tsv',['order','mirror'],list(zip(panel[::2],panel[1::2])))
if __name__=='__main__':main()
