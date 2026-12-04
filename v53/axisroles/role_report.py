"""동결한 가격에서만 평가표를 작성한다."""
import gzip
import io
import tempfile
from pathlib import Path
import subprocess

import numpy as np

from role_inputs import HERE, EXTRA, PRIMARY, atomic, orders, patterns, speeds, synthetic_charts, read_synth, roles
from role_model import BLOCKS


def metric(arr,target,mask):
    e=abs(arr[mask].max(1)-target[mask])
    if not len(e): return dict(n=0)
    return dict(n=len(e),mae=float(e.mean()),median=float(np.median(e)),p90=float(np.quantile(e,.9)),
                worst=float(e.max()),over100=int(sum(e>100)))


def parallel_scores(base,work,prices,p):
    z=base.copy()
    for j,block in enumerate(BLOCKS):
        z[...,j] += np.sum((work[...,block]/10.)**p*prices[block],axis=-1)
    return z


def native_price(exe,base,work,prices,p):
    buf=io.StringIO()
    np.savetxt(buf,np.column_stack((base.reshape(-1,2),work.reshape(-1,5))),fmt='%.17g')
    args=[exe,'price',str(p),*map(str,prices/10.**p)]
    result=subprocess.check_output(args,input=buf.getvalue(),text=True)
    return np.loadtxt(io.StringIO(result)).reshape(base.shape)


def controls(exe, prices, power):
    layouts=[*orders,*EXTRA]
    with tempfile.TemporaryDirectory() as tmp:
        raw=read_synth(exe,list(synthetic_charts(Path(tmp),speeds)),layouts)
    cases={}
    for name in patterns:
        rows=[]
        for order in layouts:
            both=[]
            for bpm in speeds:
                base,work=raw[f'{name}_{bpm}',order]
                b=np.broadcast_to(base,(2,2)).copy()
                z=native_price(exe,b,work,prices,power)
                np.testing.assert_allclose(z,parallel_scores(b,work,prices,power),atol=1.e-10,rtol=0.)
                both.append(z)
                if bpm==150 and order in orders: rows.extend(z.tolist())
            assert np.all(np.diff(both,axis=0)>=-1.e-9), (name,order)
        rows=np.array(rows)
        cases[name]=dict(jack_min=float(rows[:,0].min()),jack_max=float(rows[:,0].max()),
                         chord_min=float(rows[:,1].min()),chord_max=float(rows[:,1].max()),
                         original_keyboard=rows[0].tolist(),original_controller=rows[1].tolist())
    return dict(base_layout_speed_pairs=468,extra_layout_speed_pairs=312,devices=2,
                extra_layouts=EXTRA,cases=cases)


def baseline_speed(d,exe):
    with gzip.open(HERE.parent/'rounds/results/speed_input.tsv.gz','rt') as f:
        raw=[line.split() for line in f]
    assert np.array_equal(d['md'],[r[0] for r in raw])
    raw=np.asarray([r[1:] for r in raw],float).reshape(-1,2)
    buf=io.StringIO()
    np.savetxt(buf,raw,fmt='%.17g')
    out=subprocess.check_output([exe,'scale'],input=buf.getvalue(),text=True)
    scaled=np.loadtxt(io.StringIO(out)).reshape(-1,3,2)
    np.testing.assert_allclose(scaled[:,1],d['x'][:,3:5],atol=.005001,rtol=0.)
    return scaled


def report(d,frozen,args,private):
    base=baseline_speed(d,args.exe)
    rates=np.array(frozen['prices'])
    p=frozen['choice']['p']; power=p['power']; moment=p['moment']
    work=np.mean(d['work']**moment,axis=2)**(1./moment)
    now=native_price(args.exe,base,work,rates,power)
    diff=float(np.max(abs(now-parallel_scores(base,work,rates,power))))
    assert diff<1.e-9 and np.all(np.diff(now,axis=1)>=0.)
    z=d['x'].copy()
    z[:,3:5]=np.round(now[:,1],2)
    study=d['study']; ids=d['ids']; old=d['x']
    with np.load('s_inputs.npz') as original:
        from radar_s import trainset
        _,_,_,legacy_dev,_=trainset(original)
    older=d['held']&~np.isin(d['family'],d['family'][legacy_dev])
    base_peaks=old.argmax(1)
    bands={'under3':d['hard']<3,'3to6':(d['hard']>=3)&(d['hard']<6),
           '6to24':(d['hard']>=6)&(d['hard']<24),'24to26':(d['hard']>=24)&(d['hard']<=26),
           'over26':d['hard']>26}
    scores={}
    arm=d['arm']; solo=d['solo']
    for tag,arr in [('S',old),('axisroles',z)]:
        six=arr[:,PRIMARY]; lead=six.argmax(1)
        all_six=np.zeros((len(study.keys),6)); all_six[ids]=six
        user=roles(study,all_six)
        measured={}
        for label,sel in dict(historical428=d['held'],without_shared_families419=older,
                              reference_disjoint252=d['clean'],outside_development245=d['strict']).items():
            measured[label]=metric(arr,d['y'],sel)
        for label,sel in bands.items(): measured[label]=metric(arr,d['y'],sel&d['held'])
        for i,name in enumerate(['NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOFLAN']):
            measured['lead_'+name]=metric(arr,d['y'],d['held']&(base_peaks==i))
        scores[tag]=dict(metrics=measured,review=int(user['winner']),specialist=int(d['role'][solo,lead[solo]].sum()),
                         returns=int(np.isin(lead[arm],[3,4]).sum()),
                         role_coverage=int(user['within_roles']),
                         changed_primary=int(sum((lead!=old[:,PRIMARY].argmax(1))&d['held'])))
    details=controls(args.exe,rates,power)
    previous=scores['S']; candidate=scores['axisroles']
    keep=all(candidate[k]>=previous[k] for k in ['review','specialist','returns','role_coverage'])
    keep &= all(candidate['metrics']['historical428'][k]<previous['metrics']['historical428'][k]
                for k in ('mae','median'))
    keep &= details['cases']['disjoint']['chord_min']>0.
    selected=d['dev']
    payload=dict(frozen=frozen,decision='후속 독립 검증 대상' if keep else '기각',model='S',
                 data=dict(timed=len(z),dev=int(sum(selected)),dev_families=len(set(d['family'][selected])),
                           dev_official=int(sum(selected&np.isfinite(d['y']))),
                           dev_table_positives=d['role'][selected].sum(0).tolist(),
                           dev_mention_positives=d['mentions'][selected].sum(0).tolist(),
                           dev_user_primary=int(study.p[ids][selected].sum()),
                           held=int(sum(d['held'])),solo=int(sum(solo)),returns=int(sum(arm))),
                 score=scores,controls=details,real_speed_pairs=2*len(z),native_max_diff=diff)
    atomic(private/'result.json',payload)
