"""동결한 연구 결과의 꼬리 복구, 개별 역할 변화, 합성 화음의 손 배정을 확인한다."""
import argparse
import csv
import itertools
import json
from pathlib import Path
import tempfile

import numpy as np

from role_inputs import HERE, atomic, digest, orders, read_synth, check_m, prepare
from role_report import metric, native_price, baseline_speed
from role_model import pair_design, score
from importlib.util import module_from_spec, spec_from_file_location
_spec = spec_from_file_location('axisroles_runner', HERE / 'train.py')
runner = module_from_spec(_spec)
_spec.loader.exec_module(runner)


def hand_grid(exe, prices, power):
    # Enumerate lane positions on one keyboard; all are repeated measurements
    # of the same alternating two-against-two topology.
    pair=[sum(1<<lane for lane in lanes) for lanes in itertools.combinations(range(7),2)]
    shapes=[(a,b) for a,b in itertools.combinations(pair,2) if not a&b]
    assert len(shapes)==105
    with tempfile.TemporaryDirectory() as tmp:
        paths=[]
        for a,b in shapes:
            for bpm in (60,150,270):
                path=Path(tmp)/f'g{a}_{b}_{bpm}.bms'
                chart=check_m.controls_f.bms([(120+12*i,(a,b)[i%2]) for i in range(96)])
                path.write_bytes(chart.replace(b'#BPM 150',f'#BPM {bpm}'.encode()))
                paths.append(path)
        # Physical geometry is enumerated exhaustively in original layout.
        # A different lane permutation only reorders the 105 comparisons.
        raw=read_synth(exe,paths,['1234567'])
    out={}
    for device in (0,1):
        groups={}
        for a,b in shapes:
            count=sum(bool(k&7) and bool(k&120) for k in (a,b))
            rows=[raw[f'g{a}_{b}_{bpm}','1234567'] for bpm in (60,150,270)]
            baseline=np.array([x[0] for x in rows])
            assert np.all(baseline==0.)
            values=native_price(exe,baseline,np.array([x[1][device] for x in rows]),prices,power)
            assert np.all(values[:,0]==0.) and np.all(np.diff(values,axis=0)>=0.)
            groups.setdefault(count,[]).append(values[:,1])
        out[['keyboard','controller'][device]]={
            str(k):dict(shapes=len(v),positive=int(sum(np.array(v)[:,1]>0.)),
                        bpm150_min=float(np.min(np.array(v)[:,1])),bpm150_max=float(np.max(np.array(v)[:,1])))
            for k,v in sorted(groups.items())}
    return out


def run(args):
    private=args.private; frozen=json.loads((private/'frozen.json').read_text())
    d=prepare(args.exe,private); groups=runner.setup(d)
    # All 101 sampled user charts and the separate legacy examples are sealed.
    fam=d['family'][d['dev']]
    assert set(fam).isdisjoint(d['study'].c.family[d['study'].reviewed])
    assert set(fam).isdisjoint(d['study'].c.family[d['study'].examples])
    p=frozen['choice']['p']; rates=np.array(frozen['prices'])
    full=(private/'trials.jsonl').read_bytes()
    trials=[json.loads(s) for s in full.splitlines()]
    with tempfile.TemporaryDirectory(dir=private) as tmp:
        path=Path(tmp)
        rows=full.splitlines(keepends=True)
        (path/'trials.jsonl').write_bytes(b''.join(rows[:-2])+rows[-2][:30])
        restored=runner.search(d,path,groups,runner.ROUNDS)
        assert (path/'trials.jsonl').read_bytes()==full and len(restored)==6000
    # Representative known misses and gains use S's exact unrounded speeds.
    base=baseline_speed(d,args.exe)[:,1]
    work=(np.mean(d['work'][:,1]**p['moment'],axis=1))**(1./p['moment'])
    z=d['x'].copy()
    z[:,3:5]=np.round(native_price(args.exe,base,work,rates,p['power']),2)
    names=['NOTES','TECH','DELAY','JACK','CHORD','SCRATCH']
    changes=[]
    review={r['md5']:r for r in csv.DictReader((HERE.parent/'review/round1.tsv').open(),delimiter='\t')}
    for i,md in enumerate(d['md']):
        if md not in review: continue
        old=d['x'][i,[0,1,2,3,4,6]].argmax(); new=z[i,[0,1,2,3,4,6]].argmax()
        if old != new or review[md]['id'] in ('23-02','26-04','15-10'):
            changes.append(dict(id=review[md]['id'],title=review[md]['title'],truth=review[md]['primary'],
                                S_role=names[old],new_role=names[new],S=d['x'][i,3:5].tolist(),candidate=z[i,3:5].tolist()))
    baseline_losses=[]
    for j in range(2):
        baseline_losses.extend(pair_design(d,p,j)[1])
    base_loss,base_terms=score(d,d['x'],d['dev'],baseline_losses)
    specialist={}
    changed_specialists=[]
    old_lead=d['x'][:,(0,1,2,3,4,6)].argmax(1)
    new_lead=z[:,(0,1,2,3,4,6)].argmax(1)
    for j,name in enumerate(names):
        sel=d['solo'] & d['role'][:,j]
        specialist[name]=dict(n=int(sum(sel)),S=int(sum(sel & (old_lead==j))),
                              candidate=int(sum(sel & (new_lead==j))),
                              lost_to={names[a]:int(sum(sel & (old_lead==j) & (new_lead==a)))
                                       for a in range(6) if a!=j and np.any(sel & (old_lead==j) & (new_lead==a))})
    for i in np.flatnonzero(d['solo'] & (new_lead!=old_lead)):
        changed_specialists.append(dict(title=str(d['study'].c.titles[d['ids'][i]]),md5=str(d['md'][i]),
            target=names[np.argmax(d['role'][i])],S=names[old_lead[i]],candidate=names[new_lead[i]],
            S_return_scores=d['x'][i,3:5].tolist(),return_scores=z[i,3:5].tolist()))
    peak_truth=d['y']
    def worst(mask):
        ids=np.flatnonzero(mask)
        i=ids[np.argmax(abs(z[ids].max(1)-peak_truth[ids]))]
        return dict(md5=str(d['md'][i]),title=str(d['study'].c.titles[d['ids'][i]]),
                    target=float(peak_truth[i]),S=float(d['x'][i].max()),candidate=float(z[i].max()))
    ablations={}
    for feature,name in enumerate(('single_return','anchor_return','shared_grip','bilateral_change','hand_change')):
        if rates[feature]==0.: continue
        remaining=rates.copy(); remaining[feature]=0.
        part=d['x'].copy()
        part[:,3:5]=np.round(native_price(args.exe,base,work,remaining,p['power']),2)
        lead=part[:,(0,1,2,3,4,6)].argmax(1)
        solo=d['solo']; arm=d['arm']
        ablations['without_'+name]=dict(
            held=metric(part,d['y'],d['held']),
            specialist=int(sum(d['role'][solo,lead[solo]])),
            returns=int(sum(np.isin(lead[arm],(3,4)))))
    oj=np.array([int(float(d['study'].stats[k]['oj'] or -1)) for k in d['ids']])
    out=dict(resumed_last_two_identical=True,trial_log_sha256=digest(private/'trials.jsonl'),
             all_101_review_families_disjoint=True,historical_examples_disjoint=True,
             reference_free245_family_disjoint=True,
             frozen_ablation=ablations,development_S_loss=base_loss,development_S_components=base_terms,
             specialist_by_axis=specialist,specialist_changes=changed_specialists,role_changes=changes,worst_held=worst(d['held']),
             OJ={str(k):dict(timed=int(sum(oj==k)),rated_held=int(sum((oj==k)&d['held'])),
                             candidate=metric(z,d['y'],(oj==k)&d['held'])) for k in range(1,9)},
             disjoint_grip_grid=hand_grid(args.exe,rates,p['power']))
    atomic(private/'audit.json',out)
    # All rows contain only sums or learned coefficients. No player data.
    import gzip
    with (private/'results.tsv.gz').open('wb') as stream:
        with gzip.GzipFile(fileobj=stream,mode='wb',mtime=0,filename='') as dst:
            head=['round','index','loss','mae','p90','positive_shortfall','mention_shortfall','single_rank_gap',
                  'synth_rank_shortfall','oof_sha256',*sorted(p)]
            dst.write(('\t'.join(head)+'\n').encode())
            for r in trials:
                row=[r['round']+1,r['index'],r['loss'],*r['metrics'],r['prediction_sha256'],*[r['p'][k] for k in sorted(p)]]
                dst.write(('\t'.join(map(str,row))+'\n').encode())
    print('복구·동작·집계 검증 완료',len(trials))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=lambda s:Path(s).resolve())
    parser.add_argument('private',type=lambda s:Path(s).resolve())
    run(parser.parse_args())
