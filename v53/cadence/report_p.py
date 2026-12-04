"""Reproduce the O/P aggregate audit. Native replay rows stay out of the release."""
from prepare_p import HERE,development_set
from baseline_o import *
from units import measured
from probe import read
from report_l import panel,joined
import csv,io
OUT=HERE/'results'
def emit(name,header,rows):
    text=io.StringIO()
    csv.writer(text,delimiter='\t',lineterminator='\n').writerows([header,*rows])
    blob=text.getvalue().encode()
    (OUT/name).write_bytes(gzip.compress(blob,mtime=0) if name.endswith('.gz') else blob)
def native(file,ids):
    rows=[s.split() for s in Path(file).read_text().splitlines()]
    assert [r[0] for r in rows]==ids
    return np.array([r[1:] for r in rows],float).reshape(-1,5,6)
def main(signal,old,new):
    d,tab,ids,_,_,solo=inputs()
    keys,x,_=measured(signal)
    assert keys==[d.keys[i] for i in ids]
    o,p=[table(path) for path in (HERE.parent/'returns/results/charts-v53o.tsv.gz',OUT/'charts-v53p.tsv.gz')]
    assert list(o)==list(p)==d.keys
    for k in o:
        assert o[k][9:-1]==p[k][9:-1] and o[k][6:9:2]==p[k][6:9:2]
        if o[k][-1]=='summary':assert o[k]==p[k]
    full=[np.array([r[1:9] for r in t.values()],float) for t in (o,p)]
    vv=[native(f,keys) for f in (old,new)]
    for scores,v in zip(full,vv):
        assert np.isfinite(scores).all() and scores.min()>=0
        assert np.array_equal(scores[ids,:5],v[:,0,:5])
        assert np.array_equal(v[:,0],v[:,1]) and np.array_equal(v[:,0,:5],v[:,2,:5]) and not v[:,2,5].any()
    h=d.hard[ids];known=np.isfinite(h);ref=reference(h)
    train=development_set(d)[ids];split=d.c.split[ids]
    assert train.sum()==808 and known.sum()==1236
    settled=np.array([p[k][-1]=='timed' for k in keys])
    arm=panels(d)[0][ids]
    title=np.asarray(d.c.titles)[ids]
    oj=np.array([int(d.stats[i]['oj'] or -1) for i in ids])
    result=[z[ids] for z in full]
    winners=[z[:,PRIMARY].argmax(1) for z in result]
    peak=[z.max(1) for z in result]
    err=[abs(z-ref) for z in peak]
    allrows=np.ones(len(ids),bool)
    control=(split!='development')&known
    changes=winners[0]!=winners[1]
    speed,width,overlap=x[:,56:59].T
    rate=x[:,42]
    rows=[]
    def group(label,use):
        sel=use&known
        def state(q):
            if not sel.any():return ['']*4
            a=err[q][sel]
            return [round(np.median(a),2),round(np.mean(a),2),int(sum(a>100)),round(np.median(peak[q][sel]-ref[sel]),2)]
        rows.append([label,sum(use),sum(use&settled),sum(sel),sum(use&changes),*state(0),*state(1),
                     sum(sel&(err[1]<err[0])),sum(sel&(err[1]>err[0])),
                     *[round(np.median(z[use,a]),2) if use.any() else '' for z in result for a in (3,4)],sum(use&~known)])
    for label,use in [('clock',allrows),('high',d.high[ids]),('high_outside_fit',d.high[ids]&~train),
             ('fit',train),('outside_fit',known&~train),('nondevelopment',control),
             ('complete_nondevelopment',control&settled),('high_complete',d.high[ids]&settled),
             ('HARD_1_to_5',h<6),('HARD_27_plus',h>=27),('arm',arm),('width_ge_3',width>=3),
             ('wide_often_shared',(width>=3)&(overlap>=.5)),('wide_less_shared',(width>=3)&(overlap<.5)),
             ('dense_narrow',(width<3)&(rate>=30)),('low_rate_wide',(width>=3)&(speed<100))]:
        group(label,use)
    for n in range(1,int(np.nanmax(h))+1):
        group(f'HARD_{n}',(h>=n)&(h<n+1))
    for n in range(9):group(f'OJ_{n}',oj==n)
    for j in range(6):group('nondev_O_'+NAMES[j],control&(winners[0]==j))
    for a,b in zip([0,80,100,120,140,160,180],[80,100,120,140,160,180,np.inf]):
        for c,e in zip([0,15,20,25,30,35],[15,20,25,30,35,np.inf]):
            group(f'bpm16_{a}_{b}_rate_{c}_{e}',(speed>=a)&(speed<b)&(rate>=c)&(rate<e))
    emit('cohorts.tsv',['group','onsets','complete','HARD_known','top6_changes',
        *[v+'_'+s for v in 'OP' for s in ('MedAE','MAE','gt100','median_bias')],'closer','farther','O_med_JACK','O_med_CHORD','P_med_JACK','P_med_CHORD','onsets_without_HARD'],rows)
    def detail(i):
        j=ids[i]
        return [keys[i],title[i],split[i],int(train[i]),p[keys[i]][-1],d.stats[j]['walkure_hard'],d.stats[j]['oj'],
           *np.round(x[i,[56,42,59,57,58,60,61]],4),joined(d.p[j]),joined(d.tags[j]),*[NAMES[w[i]] for w in winners],
           *[v for z in result for v in z[i]],*[round(e[i],2) if known[i] else '' for e in err],int(known[i])]
    header=['md5','title','split','fit','source','HARD','oj','repeat_bpm16','effective_keys_per_s','maximizing_span_s',
            'mean_width_on_returns','multi_return_fraction','single_rate','paired_rate','primary_review','tags','O_top6','P_top6',
            *[v+'_'+a for v in 'OP' for a in AXES],'O_abs_error','P_abs_error','HARD_known']
    emit('all.tsv.gz',header,[detail(i) for i in range(len(ids))])
    emit('review.tsv',header,[detail(i) for i in np.flatnonzero(d.p[ids].any(1))])
    emit('nondevelopment.tsv',header,[detail(i) for i in np.argsort(err[0]-err[1]) if control[i]])
    emit('changes.tsv',header,[detail(i) for i in np.flatnonzero(changes)])
    cases=[r['md5'] for r in csv.DictReader((OUT/'screens.tsv').open(),delimiter='\t')]
    emit('examples.tsv',header,[detail(keys.index(k)) for k in cases])
    # Neighbours only for diagnostics. Standardize the four onset metrics over the whole corpus.
    coord=np.array([speed,rate,width,overlap]).T
    u=coord/coord.std(0)
    near=[]
    for k in cases[:2]:
        distance=np.linalg.norm(u-u[keys.index(k)],axis=1)
        for i in [j for j in np.argsort(distance) if keys[j] not in cases[:2]][:25]:
            near.append([k,round(distance[i],4),*detail(i)])
    emit('neighbours.tsv',['example','distance',*header],near)
    for z in full:print(roles(d,z[:,PRIMARY]))
    print('six/eight winner changes',changes.sum(),sum(result[0].argmax(1)!=result[1].argmax(1)))
    print('1..5 eight changes',sum((h<6)&(result[0].argmax(1)!=result[1].argmax(1))))
    print('unlabelled speed clocks',sum(((d.c.split=='development')&d.other)[ids]))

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
    rows=[panel(d,full[0][:,PRIMARY],full[1][:,PRIMARY],label,sel,truth) for label,sel,truth in groups]
    emit('panels.tsv',['cohort','charts','families',*[v+'_'+s for v in 'OP' for s in ('top1','top2','within80','tie')],
                       'gains','losses','change_pp','resample_low','resample_high'],rows)
    speed_rows=[]
    for label,a in [('JACK',3),('CHORD',4),('keyboard_max',None),('SCRATCH_onsets',5)]:
        values=[(v[:,:,:5].max(2) if a is None else v[:,:,a])[:,[3,0,4]] for v in vv]
        drops=[np.diff(v,axis=1).min(1) for v in values]
        print(label,[(sum(x<0),round(min(x),2)) for x in drops])
        for i in np.flatnonzero(np.minimum(*drops)<0):
            speed_rows.append([label,keys[i],title[i],*[t for v,g in zip(values,drops) for t in [*v[i],round(g[i],2)]]])
    emit('reversals.tsv',['axis','md5','title',*[v+'_'+s for v in 'OP' for s in ('98','100','102','min_delta')]],speed_rows)
    rows=[]
    for r in read(HERE.parent/'risk/results/matched-players.tsv.gz'):
        if float(r['cost_factor'])!=1.5:continue
        i,j=[d.index[r[k]] for k in ('costly','comparison')]
        if not (timed[i] and timed[j]):continue
        observed=int(r['comparison_only_clear'])-int(r['costly_only_clear'])
        gaps=[round(z[i].max()-z[j].max(),2) for z in full]
        rows.append([r['lamp'],r['population'],d.keys[i],d.keys[j],int(r['shared_players']),observed,*gaps])
    emit('pairs.tsv',['lamp','population','costly','comparison','shared_players','clear_difference','O_peak_gap','P_peak_gap'],rows)
    for lamp,pop in sorted(set(tuple(r[:2]) for r in rows)):
        use=[r for r in rows if r[:2]==[lamp,pop] and r[5]]
        print(lamp,pop,len(use),*[sum(r[5]*r[i]>0 for r in use) for i in [6,7]])
if __name__=='__main__':main(*sys.argv[1:])
