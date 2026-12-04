"""Compare complete P and Q clocks and assemble the Q native table."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
V=HERE.parent/'cadence'
sys.path.insert(0,str(V))
from prepare_p import development_set
from baseline_o import *
from report_l import panel
import csv,io
OUT=HERE/'results'
def emit(name,header,rows):
    text=io.StringIO()
    csv.writer(text,delimiter='\t',lineterminator='\n').writerows([header,*rows])
    blob=text.getvalue().encode()
    (OUT/name).write_bytes(gzip.compress(blob,mtime=0) if name.endswith('.gz') else blob)

def read(file,keys):
    rows=[s.split() for s in Path(file).read_text().splitlines()]
    assert [r[0] for r in rows]==list(keys)
    return np.array([r[1:] for r in rows],float)
def main(live,verify,old,signal,lamps):
    d,tab,ids,_,_,solo=inputs()
    keys=[d.keys[i] for i in ids]
    o=table(V/'results/charts-v53p.tsv.gz')
    assert list(o)==d.keys
    p={k:list(row) for k,row in o.items()}
    current,constant=[read(file,keys).reshape(-1,3,2) for file in (live,verify)]
    previous=read(old,keys).reshape(-1,5,6)[:,[3,0,4],3:5]
    units=np.load(signal)['v'][:,[3,0,4],126]
    assert np.isfinite(current).all() and (current>=0.).all()
    assert np.all(np.diff(current,axis=1)>=0.)
    print('max absolute clock jitter',np.max(abs(current-constant)))
    def cents(v):return np.floor(v*100.+.5)/100.
    print('jitter, changed cents',np.sum(cents(current)!=cents(constant)))
    for key,pair in zip(keys,cents(current[:,1])):
        p[key][4:6]=[f'{v:.2f}' for v in pair]
    gauges=read(lamps,d.keys)
    for k,(easy,hard,*_) in zip(d.keys,gauges):
        p[k][12:14]=[f'{v:.2f}' for v in [hard,easy]]
    data=''.join('\t'.join(r)+'\n' for r in p.values())
    (OUT/'charts-v53q.tsv.gz').write_bytes(gzip.compress(data.encode(),mtime=0))
    full=[np.array([r[1:9] for r in t.values()],float) for t in (o,p)]
    with gzip.open(V/'results/all.tsv.gz','rt') as src:records=list(csv.DictReader(src,delimiter='\t'))
    assert [r['md5'] for r in records]==keys
    speed,rate,width,overlap=np.array([[float(r[k]) for k in ('repeat_bpm16','effective_keys_per_s','mean_width_on_returns','multi_return_fraction')] for r in records]).T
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
    for j in range(6):group('nondev_P_'+NAMES[j],control&(winners[0]==j))
    for a,b in zip([0,80,100,120,140,160,180],[80,100,120,140,160,180,np.inf]):
        for c,e in zip([0,15,20,25,30,35],[15,20,25,30,35,np.inf]):
            group(f'bpm16_{a}_{b}_rate_{c}_{e}',(speed>=a)&(speed<b)&(rate>=c)&(rate<e))
    emit('cohorts.tsv',['group','onsets','complete','HARD_known','top6_changes',
        *[v+'_'+s for v in 'PQ' for s in ('MedAE','MAE','gt100','median_bias')],'closer','farther','P_med_JACK','P_med_CHORD','Q_med_JACK','Q_med_CHORD','onsets_without_HARD'],rows)

    header=['md5','title','split','source','P_top','Q_top','user_review',
            *[f'{v}_{j}_{k}' for v in ('P','Q') for j in (98,100,102) for k in ('JACK','CHORD')]]
    rows=[[k,title[i],split[i],p[k][-1],*[NAMES[w[i]] for w in winners],records[i]['primary_review'],
           *previous[i].ravel(),*cents(current[i]).ravel()] for i,k in enumerate(keys)]
    emit('tempo.tsv.gz',header,rows)
    emit('changes.tsv',header,[rows[i] for i in np.flatnonzero(changes)])
    emit('examples.tsv',header,[rows[keys.index(r['md5'])] for r in csv.DictReader((V/'results/screens.tsv').open(),delimiter='\t')])
    drops=np.flatnonzero((np.diff(previous,axis=1)<0.).any(axis=(1,2)))
    assert len(drops)==4
    emit('reversals.tsv',[*header,'P_unit98','P_unit100','P_unit102','P_raw98_approx','P_raw100_approx','P_raw102_approx'],
         [[*rows[i],*np.round(units[i],7),*np.round(previous[i,:,0]/units[i],4)] for i in drops])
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
    emit('panels.tsv',['cohort','charts','families',*[v+'_'+s for v in 'PQ' for s in ('top1','top2','within80','tie')],
                       'gains','losses','change_pp','resample_low','resample_high'],rows)

if __name__=='__main__':main(*sys.argv[1:])
