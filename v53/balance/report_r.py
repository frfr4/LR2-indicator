"""Summarize all clocks, independent panels, lamp bands and paired clear records."""
import json,io,gzip,csv
from axis_r import HERE,Q,OUT,np,radar_inputs,development_set,parent,reference,inputs
from table_r import read
from baseline_o import roles,panels,PRIMARY,NAMES
from report_l import panel
V=HERE.parent/'cadence'
AXES='NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN'.split()
def emit(name,header,rows):
    text=io.StringIO()
    csv.writer(text,delimiter='\t',lineterminator='\n').writerows([header,*rows])
    data=text.getvalue().encode()
    (OUT/name).write_bytes(gzip.compress(data,mtime=0) if name.endswith('.gz') else data)
def rows(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf8') as f:
        return list(csv.DictReader(f,delimiter='\t'))
def speed(keys):
    native=read('nativeR.tsv',keys)[:,10:]
    verify=read('verifiedR.tsv',keys)
    real=read('real.tsv',keys);base=read('live.tsv',keys)
    a=np.c_[real[:,:2],base[:,2:4],real[:,2:]]
    # Independent re-decode uses the same fitted scale as the native path.
    centre=float((HERE/'axis_weights.hpp').read_text().split('centre=')[1].split(';')[0])
    def scale(x):return x*(.9874+.015*np.log1p(x/centre))
    assert np.allclose(native,scale(base),rtol=0.,atol=1e-8)
    other=scale(a)
    for z in [native,verify,other]:
        assert np.isfinite(z).all() and (np.diff(z.reshape(-1,3,2),axis=1)>=0.).all()
    print('max rescaling jitter',abs(native-verify).max(),'redecoded > 1',sum(abs(native-other).max(1)>1))
    emit('speed.tsv.gz',['md5',*[f'{method}_{s}_{axis}' for method in ['native','redecoded','integral']
         for s in (98,100,102) for axis in ['JACK','CHORD']]],
         [[k,*np.round(z,8)] for k,z in zip(keys,np.c_[native,other,verify])])
def radar(full):
    d,_,ids,_,_,solo=radar_inputs()
    keys=[d.keys[i] for i in ids]
    speed(keys)
    records=rows(V/'results/all.tsv.gz')
    assert [r['md5'] for r in records]==keys
    x,y=[z[ids] for z in full]
    top=[z.argmax(1) for z in (x,y)]
    arm=panels(d)[0][ids]
    h=d.hard[ids];known=np.isfinite(h);ref=reference(h)
    train=development_set(d)[ids];split=d.c.split[ids]
    assert train.sum()==808 and known.sum()==1236
    control=(split!='development')&known
    oj=np.array([int(d.stats[i]['oj'] or -1) for i in ids])
    six=[z[:,PRIMARY].argmax(1) for z in (x,y)]
    err=[abs(z.max(1)-ref) for z in (x,y)]
    stats=[]
    for j,a in enumerate(AXES):
        for sub,sel in [('all',np.ones(len(ids),bool)),('nondevelopment',control)]:
            use=sel&known&(top[0]==j)
            stats.append([a,sub,sum(sel),sum(use),*[v for z,e,w in zip((x,y),err,top)
                for v in (sum(sel&(z[:,j]>0)),sum(sel&(w==j)),round(np.median(z[sel,j]),2),
                     round(np.median(e[use]),2) if use.any() else 'NA')]])
    emit('axis_summary.tsv',['axis','group','n','known_Q_lead',*[v+'_'+s for v in 'QR'
        for s in ('nonzero','lead','median','peak_MedAE_on_Q_lead')]],stats)
    meta=rows(Q/'results/tempo.tsv.gz')
    assert [r['md5'] for r in meta]==keys
    settled=np.array([r['source']=='timed' for r in meta])
    header=['md5','title','split','source','axis_fit','review','ref_peak','Q_lead8','R_lead8','Q_lead6','R_lead6',
            *[v+'_'+a for v in 'QR' for a in AXES]]
    lines=[[k,meta[i]['title'],split[i],meta[i]['source'],int(train[i]),meta[i]['user_review'],
        round(ref[i],3) if known[i] else '',*[AXES[z[i]] for z in top],*[NAMES[z[i]] for z in six],*x[i],*y[i]]
        for i,k in enumerate(keys)]
    emit('axes.tsv.gz',header,lines)
    emit('changes.tsv',header,[lines[i] for i in np.flatnonzero((top[0]!=top[1])|(six[0]!=six[1]))])
    every=np.ones(len(ids),bool)
    speed16,rate=np.array([[float(r[k]) for k in ('repeat_bpm16','effective_keys_per_s')] for r in records]).T
    groups=[('clock',every),('high',d.high[ids]),('high_outside_fit',d.high[ids]&~train),
            ('fit',train),('outside_fit',known&~train),('nondevelopment',control),('complete',settled),
            ('HARD_1_to_5',h<6),('HARD_24_plus',h>=24),('HARD_27_plus',h>=27),('arm',arm)]
    groups.extend((f'HARD_{n}',(h>=n)&(h<n+1)) for n in range(1,int(np.nanmax(h))+1))
    groups.extend((f'OJ_{n}',oj==n) for n in range(9))
    for lo,hi in zip([0,80,100,120,140,160,180],[80,100,120,140,160,180,np.inf]):
        for a,b in zip([0,15,20,25,30,35],[15,20,25,30,35,np.inf]):
            groups.append((f'bpm16_{lo}_{hi}_rate_{a}_{b}',(speed16>=lo)&(speed16<hi)&(rate>=a)&(rate<b)))
    out=[]
    for label,sel in groups:
        use=sel&known
        def state(z,e):
            if not use.any():return ['']*4
            return [*np.round([np.median(e[use]),np.mean(e[use])],3),sum(e[use]>100),
                    round(np.median(z[use].max(1)-ref[use]),3)]
        out.append([label,sum(sel),sum(sel&settled),sum(use),sum(sel&(top[0]!=top[1])),sum(sel&(six[0]!=six[1])),
                    *state(x,err[0]),*state(y,err[1]),sum(use&(err[1]<err[0])),sum(use&(err[1]>err[0]))])
    emit('cohorts.tsv',['group','onsets','complete','known','changed8','changed6',*[v+'_'+s for v in 'QR'
        for s in ('MedAE','MAE','gt100','median_bias')],'closer','farther'],out)
    report={k:roles(d,z[:,PRIMARY]) for k,z in zip('QR',full)}
    (OUT/'reviews.json').write_text(json.dumps(report,indent=2,default=int)+'\n')
    # Reuse the same specialist comparisons as in O.
    timed=np.zeros(len(d.keys),bool);timed[ids]=True
    review=d.p.any(1)&timed
    jonly=np.zeros_like(d.p);jonly[:,3]=True
    conly=np.zeros_like(d.p);conly[:,4]=True
    groups=[('single_table',solo,d.tags),('single_JACK',solo&d.tags[:,3],jonly),
        ('single_NOTES',solo&d.tags[:,0],d.tags),('single_DELAY',solo&d.tags[:,2],d.tags),
        ('single_SCRATCH',solo&d.tags[:,5],d.tags),('arm',panels(d)[0]&timed,jonly|conly)]
    for a,label in [(3,jonly),(4,conly)]:
        groups.extend([('user_single_'+NAMES[a],review&d.p[:,a]&(d.p.sum(1)==1),label),
                       ('user_including_'+NAMES[a],review&d.p[:,a],label)])
    panel_rows=[panel(d,full[0][:,PRIMARY],full[1][:,PRIMARY],label,sel,truth) for label,sel,truth in groups]
    emit('panels.tsv',['cohort','charts','families',*[v+'_'+s for v in 'QR' for s in ('top1','top2','within80','tie')],
                       'gains','losses','change_pp','resample_low','resample_high'],panel_rows)

def lamps(c,md,Y,train,L,timed,p,q):
    n,t,nom,poor=L[:,[30,34,35,36]].T
    header=['md5','title','split','gauge_fit_group','onsets','heads','TOTAL','default','gain','low_rec_pct','hard_poor','budget',
            'Q_easy','Q_hard','R_easy','R_hard','reference_easy','reference_hard']
    detail=[[k,c.titles[i],c.split[i],int(train[i]),int(timed[i]),int(n[i]),int(t[i]),int(nom[i]),
        round(1.2*t[i]/n[i],6),round(max(0.,1-t[i]/nom[i])*100.,5),round(poor[i],5),int(L[i,281]),
        *p[i],*q[i],*[v if np.isfinite(v) else 'NA' for v in Y[i]]] for i,k in enumerate(md)]
    emit('lamps.tsv.gz',header,detail)
    emit('inversions.tsv',header,[detail[i] for i in np.flatnonzero((q[:,0]>q[:,1])|(p[:,0]>p[:,1]))])
    dispersion=[]
    for label,sel in [('outside',~train&np.isfinite(Y[:,1])),('with_onsets',timed),('without_onsets',~timed)]:
        for name,source in zip(('Q','R','reference'),(p,q,Y)):
            use=sel&np.isfinite(source).all(1)&(t>=50)
            if not use.any():continue
            delta=source[use,1]-source[use,0]
            dispersion.append([label,name,len(delta),*np.round([delta.mean(),np.median(delta),
                delta.std(),delta.min(),delta.max()],5),sum(delta<0.)])
    emit('separation.tsv',['sample','model','n','mean','median','sd','min','max','inversions'],dispersion)
    grouped=[('development_fit',train),('outside',~train),('outside_low_rec',~train&(t<nom)),
        ('outside_nominal_plus',~train&(t>=nom)),('outside_poor_gt10',~train&(poor>10)),
        ('outside_poor_10',~train&(poor==10)),('outside_low_rec_30pct',~train&(t<=.70*nom))]
    out=[];worst=[];intervals=[]
    rng=np.random.default_rng(53018)
    for j,name in enumerate(['EASY','HARD','HARD-EASY']):
        def column(a):return a[:,j] if j<2 else a[:,1]-a[:,0]
        truth=column(Y);good=np.isfinite(truth);band=truth if j<2 else Y[:,1]
        errs=[abs(np.rint(100*column(v))-np.rint(100*truth))/100 for v in [p,q]]
        for group,sel in [*grouped,('outside_1_5',~train&(band<6)),('outside_24_plus',~train&(band>=24)),
             *[(f'outside_star_{a}',~train&(band>=a)&(band<a+1)) for a in range(1,30)]]:
            use=good&sel
            if not use.any():continue
            def summary(e):
                a=e[use];hit=(a<np.where(truth[use]<25,.30,.20))&(truth[use]<=28)
                return [*np.round([a.mean(),np.median(a),np.quantile(a,.9),np.sqrt(np.mean(a*a)),a.max()],5),sum(hit) if j<2 else '']
            out.append([name,group,sum(use),sum(use&(truth<=28)) if j<2 else '',*summary(errs[0]),*summary(errs[1]),
                        sum(use&(errs[0]>errs[1])),sum(use&(errs[0]<errs[1]))])
        test=good&~train
        for i in sorted(np.flatnonzero(test),key=lambda i:-errs[1][i])[:20]:
            worst.append([name,errs[0][i],errs[1][i],*detail[i]])
        fam,inv=np.unique(c.family[test],return_inverse=True)
        totals=np.bincount(inv,weights=(errs[1]-errs[0])[test]);counts=np.bincount(inv)
        ix=rng.integers(0,len(fam),size=(5000,len(fam)))
        dist=totals[ix].sum(1)/counts[ix].sum(1)
        intervals.append([name,sum(test),len(fam),*np.round([totals.sum()/counts.sum(),*np.quantile(dist,[.025,.975])],5)])
    emit('lamp_errors.tsv',['lamp','sample','n','strict_eligible',*[v+'_'+k for v in 'QR' for k in
         ['MAE','MedAE','p90','rms','worst','strict']],'closer','farther'],out)
    emit('worst.tsv',['lamp','Q_error','R_error',*header],worst)
    emit('uncertainty.tsv',['target','n','families','delta_MAE','family_p025','family_p975'],intervals)
    data=rows(HERE.parent/'risk/results/matched-players.tsv.gz')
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
    emit('cost_pairs.tsv',['lamp','population','sample','n','Q_agree','R_agree','Q_tie','R_tie'],
        [[*k,len(v),*(np.array(v)>0).sum(0),*(np.array(v)==0).sum(0)] for k,v in groups.items()])
def main():
    c,md,pop,Y,train,fold,m,L,rich,timed=inputs()
    with gzip.open(OUT/'charts-v53r.tsv.gz','rt') as f:current=[s.split() for s in f]
    tables=[np.array(t) for t in [parent(),current]]
    assert all(np.array_equal(t[:,0],md) for t in tables)
    full=[t[:,1:9].astype(float) for t in tables]
    radar(full)
    lamps(c,md,Y,train,L,timed,*[t[:,13:11:-1].astype(float) for t in tables])
    a={r['md5']:r for r in rows(OUT/'axes.tsv.gz')}
    b={r['md5']:r for r in rows(OUT/'lamps.tsv.gz')}
    focus=[{**a[r['md5']],**b[r['md5']]} for r in rows(Q/'results/examples.tsv')]
    emit('examples.tsv',list(focus[0]),[list(r.values()) for r in focus])
    # Keep the earlier distances and published practice examples fixed.
    for name in ['neighbours','field-notes']:
        basis=rows(V/'results'/(name+'.tsv'))
        columns=[f for f in ('example','distance','reported_bpm','repeat_bpm16','effective_keys_per_s',
                 'maximizing_span_s','mean_width_on_returns','multi_return_fraction') if f in basis[0]]
        emit(name+'.tsv',columns+list(focus[0]),[[*[r[col] for col in columns],
             *{**a[r['md5']],**b[r['md5']]}.values()] for r in basis])
if __name__=='__main__':main()
