"""Re-fit common physical conversion coefficients with a deployed parameter prior.

Role relations are historical ranking constraints, not absolute score labels.
All fold coefficients and predictions remain outside Git. Each round is frozen
and executed separately so later hypotheses can use previous failure diagnoses.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
import numpy as np
from scipy.optimize import minimize
import metrics as m
import physical
from contracts import finite_array, require_ids, require_family_folds

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
EPS=1e-9
PRIOR=np.array([0.96645007892965595,0.022079985491430556,0.01122136611206553,0.0040764389418648048]+[0.]*60)
ROUNDS={'R1':4,'R2':13,'R3':40,'R4':64}
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text())
jsonl=lambda p:[json.loads(line) for line in gzip.open(p,'rt')]
save=m.save

def load(private,gauge):
    rows=read(private/'role-regression.json')['rows']
    features=m.pooled(jsonl(private/'clock-features.jsonl.gz'))
    if len(rows)!=91 or len(features)!=2835:raise ValueError('Fixed role/clock denominator differs')
    ids=[r['md5'] for r in rows]; require_ids('roles',ids,ids)
    families=np.array([r['family'] for r in rows])
    if len(set(families))!=87:raise ValueError('Family denominator differs')
    folds=require_family_folds(ids,families,[r['fold'] for r in rows])
    x=finite_array('features',[features[i] for i in ids],(91,64),nonnegative=True)
    base=finite_array('baseline',[r['baseline'] for r in rows],(91,8),nonnegative=True)
    metadata={name:read(gauge/'metadata'/(name+'.json')) for name in ('insane','satellite','stella')}
    groups=m.group_masks(rows,metadata)
    raw=gzip.decompress((REPO/'v54/results/charts-v54.tsv.gz').read_bytes())
    protocol=read(HERE/'protocol.json')
    if sha(raw)!=protocol['evidence']['fixed_catalogue_sha256']:raise ValueError('Catalogue changed')
    catalog={r[0]:np.array(r[1:9],float) for line in raw.decode().splitlines() if (r:=line.split('\t'))}
    catids=sorted(catalog);require_ids('catalogue',catids,catids)
    if len(catids)!=2640:raise ValueError('Fixed catalogue denominator differs')
    catx=finite_array('catalogue features',[features[i] for i in catids],(2640,64),nonnegative=True)
    catbase=finite_array('catalogue baseline',[catalog[i] for i in catids],(2640,8),nonnegative=True)
    native_raw=catx@PRIOR
    native_display=np.floor(native_raw*100.+.5)/100.
    delta=native_display-catbase[:,0]
    report={'charts':2640,'nonidentical_display':int(np.count_nonzero(delta)),
        'maximum_display_difference':float(np.max(np.abs(delta))),
        'role_nonidentical_display':int(np.count_nonzero(m.predictions(base,x@PRIOR)[:,0]-base[:,0])),
        'meaning':'Native4 physical terms, remeasured from same archived original clocks; coefficient prior, not old displayed-score input'}
    save(HERE/'native-basis-check.json',report)
    if np.any(delta):raise ValueError('Native terms do not reproduce deployed2640 NOTES displays exactly')
    if report['role_nonidentical_display']:raise ValueError('Native terms do not reproduce91 role baselines')
    return rows,ids,families,folds,x,base,groups,catids,catx,catbase

def fit(x,rows,prior,ridge):
    primary=m.primary_mask(rows)
    baseline=np.array([r['baseline'] for r in rows])[:,m.COLS]
    positive=primary[:,0]
    bound=np.zeros(len(rows))
    for i in range(len(rows)):
        selected=(~primary[i]) if positive[i] else primary[i].copy()
        selected[0]=False;bound[i]=max(1.,float(baseline[i,selected].max()))
    sign=np.where(positive,1.,-1.)
    counts=Counter(r['family'] for r in rows)
    weight=np.array([1./counts[r['family']] for r in rows]);weight/=weight.sum()
    scale=np.sqrt(np.mean(x*x,axis=0));scale=np.where(scale>1e-12,scale,1.)
    a=100.*x/scale/bound[:,None]
    center=prior*scale/100.
    # Penalty is in relative score-effect units at the training-fold mean
    # comparison magnitude. This scale is never taken from held-out charts.
    effect_scale=100./float(np.mean(bound))
    def objective(theta):
        residual=np.maximum(0.,.01-sign*(a@theta-1.))
        displacement=theta-center
        penalty=ridge*effect_scale**2
        loss=float(weight@(residual*residual)+penalty*(displacement@displacement))
        gradient=-2.*a.T@(weight*residual*sign)+2.*penalty*displacement
        if not np.isfinite(loss) or not np.isfinite(gradient).all():raise ValueError('Nonfinite objective')
        return loss,gradient
    result=minimize(objective,center.copy(),method='L-BFGS-B',jac=True,
        bounds=[(0.,None)]*len(prior),options={'maxiter':20000,'ftol':1e-13,'gtol':1e-9,'maxls':60})
    if not result.success:raise ValueError('Optimizer failed: '+str(result.message))
    coefficient=finite_array('fit coefficient',100.*result.x/scale,(len(prior),),nonnegative=True)
    return coefficient,{'objective':float(result.fun),'iterations':int(result.nit),
        'training_charts':len(rows),'training_families':len(counts),
        'scale':scale.tolist(),'prior':prior.tolist(),'effect_scale':effect_scale,
        'maximum_coefficient_change_from_prior':float(np.max(np.abs(coefficient-prior)))}

def physical_report(private,coefficient,columns):
    matrix=jsonl(private/'matrix-features.jsonl.gz');index=physical.MatrixIndex(matrix)
    if len(matrix)!=1116 or len(index)!=1116:raise ValueError('Fixed physical1116 denominator differs')
    x=finite_array('physical features',[r['features'] for r in matrix],(1116,64),nonnegative=True)
    raw=x[:,columns]@coefficient
    report=physical.physical_report(matrix,index,raw)
    jackraw=[];jackdisplay=[]
    for case in sorted({r['case'] for r in matrix}):
        for layout in physical.LAYOUTS:
            for first,last in zip(physical.RATES,physical.RATES[1:]):
                a=matrix[index[case,layout,first,'keyboard']];b=matrix[index[case,layout,last,'keyboard']]
                jackraw.append(b['baseline_jack_raw']-a['baseline_jack_raw'])
                jackdisplay.append(b['baseline'][3]-a['baseline'][3])
    report['unchanged_native_jack_speed']={'unique_pairs':len(jackraw),
        'raw_decreases':sum(v < -EPS for v in jackraw),'display_decreases':sum(v < -EPS for v in jackdisplay),
        'raw_minimum':min(jackraw),'display_minimum':min(jackdisplay),'scope':'v54 unchangedJACK path, no candidate product integration claim'}
    report['measured_motion_gates_passed'] &= not any(v < -EPS for v in jackraw+jackdisplay)
    recovery=jsonl(private/'recovery-features.jsonl.gz')
    if len(recovery)!=288:raise ValueError('Prefix denominator differs')
    without=finite_array('prefix without',[r['without'] for r in recovery],(288,64),nonnegative=True)
    with_=finite_array('prefix with',[r['with'] for r in recovery],(288,64),nonnegative=True)
    old=np.array([r['baseline_with']-r['baseline_without'] for r in recovery])
    new=(with_[:,columns]-without[:,columns])@coefficient
    lost=(old>EPS)&(new<=EPS)
    prefix={'conditions':288,'baseline_positive':int((old>EPS).sum()),'lost_positive':int(lost.sum()),
        'negative':int((new < -EPS).sum()),'new_negative_vs_baseline':int(((old>=-EPS)&(new < -EPS)).sum()),
        'baseline_negative':int((old < -EPS).sum()),'minimum':float(new.min()),'maximum':float(new.max()),
        'by_rest_seconds':{str(rest):{'conditions':sum(r['rest_seconds']==rest for r in recovery),
            'lost_positive':int(lost[np.array([r['rest_seconds']==rest for r in recovery])].sum())}
            for rest in (.5,1.5,4.,16.)}}
    # Four prior physical terms must reproduce the actually measured baseline,
    # including different layout conditions, before evaluating a candidate.
    delta=without@PRIOR-np.array([r['baseline_without'] for r in recovery])
    if np.max(np.abs(delta))>EPS:raise ValueError('Prefix native basis does not reconstruct baseline')
    delta_with=with_@PRIOR-np.array([r['baseline_with'] for r in recovery])
    if np.max(np.abs(delta_with))>EPS:raise ValueError('Prefix native basis with prior actions does not reconstruct baseline')
    prefix['native_basis_without_max_error']=float(np.max(np.abs(delta)))
    prefix['native_basis_with_max_error']=float(np.max(np.abs(delta_with)))
    return report,prefix,raw,new

def gauge_report(private,columns,coefficient):
    rows=jsonl(private/'gauge-controls.jsonl.gz')
    if len(rows)!=48:raise ValueError('Gauge control denominator differs')
    index={(r['id'],r['layout'],r['device'],r['total_condition']):i for i,r in enumerate(rows)}
    if len(index)!=48:raise ValueError('Duplicated gauge condition')
    x=finite_array('gauge control features',[r['features'] for r in rows],(48,64),nonnegative=True)
    changes=[];legacy=[];neutral=[]
    predicted=x[:,columns]@coefficient;baseline=x@PRIOR
    for md in sorted({r['id'] for r in rows}):
        for layout in physical.LAYOUTS:
            for device in physical.DEVICES:
                a=index[md,layout,device,'actual'];b=index[md,layout,device,'default']
                changes.append(float(np.max(np.abs(x[a,4:]-x[b,4:]))))
                legacy.append(float(np.max(np.abs(x[a,:4]-x[b,:4]))))
                neutral.append(predicted[b]-baseline[b])
    report={'originals':2,'conditions':48,'paired_total_controls':24,
        'new60feature_max_TOTAL_difference':max(changes),'legacy4term_max_TOTAL_difference':max(legacy),
        'neutralized_physical_increases':int(sum(v>EPS for v in neutral)),
        'neutralized_minimum_change':float(min(neutral)),'neutralized_maximum_change':float(max(neutral)),
        'interpretation':'Gauge-only controls are never lampdifficulty or upward physical training targets. Any defaultTOTAL physical increase above1e-9 fails the common causal preservation gate. Legacy4coupling retained explicitly.'}
    return report,not any(changes) and not any(v>EPS for v in neutral)

def freeze(args):
    stage=args.round; private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError('Private input/model path must be outside Git')
    lockpath=HERE/(stage+'-lock.json')
    if lockpath.exists():raise ValueError('Round already frozen')
    count=ROUNDS[stage]
    names=['protocol.json','prefit-amendment-1.json','prefit-amendment-2.json','features.hpp','extract.cpp','recovery.cpp','gauge_controls.cpp','train.py','metrics.py','physical.py','contracts.py']
    prior_round=None if stage=='R1' else 'R'+str(int(stage[1])-1)
    if prior_round and not (HERE/(prior_round+'-evaluation.json')).exists():raise ValueError('Previous round not completed')
    lock={'schema':'v56-notes-round-lock-1','round':stage,'frozen_utc':datetime.now(timezone.utc).isoformat(),
        'features':list(range(count)),'coefficient_prior':PRIOR[:count].tolist(),
        'ridge_values':[.01,.1,1.],'planned_fits':18,'new_fits_at_freeze':0,
        'source_sha256':{name:sha((HERE/name).read_bytes()) for name in names},
        'input_sha256':{name:sha((private/name).read_bytes()) for name in ('role-regression.json','clock-features.jsonl.gz','matrix-features.jsonl.gz','recovery-features.jsonl.gz','gauge-controls.jsonl.gz')},
        'prior_round':prior_round,'prior_round_result_sha256':sha((HERE/(prior_round+'-evaluation.json')).read_bytes()) if prior_round else None,
        'causal_diagnosis':args.diagnosis,'loss_prior_units':'ridge * (100 / training_mean_comparison)^2 * squared distance of normalized coefficients from deployed prior',
        'common_protocol_commit':'d38148c683d7668c98dadee6eb64376f4458a0d4'}
    save(lockpath,lock);print(json.dumps({'frozen':stage,'sha256':sha(lockpath.read_bytes())}))

def main(args):
    if args.freeze:return freeze(args)
    private=args.private.resolve();stage=args.round
    lock=read(HERE/(stage+'-lock.json'))
    for name,expected in lock['source_sha256'].items():
        if sha((HERE/name).read_bytes())!=expected:raise ValueError('Frozen source changed: '+name)
    for name,expected in lock['input_sha256'].items():
        if sha((private/name).read_bytes())!=expected:raise ValueError('Frozen input changed: '+name)
    if (HERE/(stage+'-evaluation.json')).exists():raise ValueError('Round already executed')
    data,ids,families,folds,x,base,groups,catids,catx,catbase=load(private,args.gauge_private)
    primary=m.primary_mask(data);base_report=m.evaluate(base,data,groups);_,base_hits=m.metrics(base,primary,families)
    save(HERE/'baseline-role-regression.json',{'groups':base_report,'historically_exposed':True})
    columns=np.array(lock['features']);prior=PRIOR[columns]
    modeldir=private/'models';modeldir.mkdir(exist_ok=True)
    settings=[];ledger=[]
    for ridge in lock['ridge_values']:
        key=f'{stage}-ridge-{ridge:g}';oof=np.zeros(91)
        for held in (*range(5),-1):
            use=folds!=held if held>=0 else np.ones(91,bool)
            trainrows=[r for r,t in zip(data,use) if t]
            started_utc=datetime.now(timezone.utc).isoformat()
            begin=time.monotonic();coef,info=fit(x[use][:,columns],trainrows,prior,ridge)
            elapsed=time.monotonic()-begin
            completed_utc=datetime.now(timezone.utc).isoformat()
            model={'schema':'v56-notes-physical-coefficients-1','round':stage,'ridge':ridge,'held_family_fold':held,
                'columns':columns.tolist(),'coefficient':coef.tolist(),'intercept':0.,'training_ids':np.array(ids)[use].tolist(),
                'training_families':sorted(set(families[use])),'normalization':info,'product_accepted':False}
            path=modeldir/(key+f'-fold-{held}.json');save(path,model)
            if held>=0:oof[~use]=x[~use][:,columns]@coef
            else:fullcoef=coef
            record={'round':stage,'ridge':ridge,'held_family_fold':held,'features':len(columns),'status':'completed',
                'model_sha256':sha(path.read_bytes()),'elapsed_seconds':elapsed,
                'started_utc':started_utc,'completed_utc':completed_utc,
                'round_lock_sha256':sha((HERE/(stage+'-lock.json')).read_bytes()),
                **{k:v for k,v in info.items() if k not in ('scale','prior')}}
            ledger.append(record)
            with (private/'fit-ledger.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
        directraw=x[:,columns]@fullcoef;direct=m.predictions(base,directraw);oofscores=m.predictions(base,oof)
        _,hit=m.metrics(direct,primary,families)
        direct_report=m.evaluate(direct,data,groups);oof_report=m.evaluate(oofscores,data,groups)
        failures=m.gates(base_report,direct_report,base_hits,hit)
        np.savez_compressed(modeldir/(key+'-predictions.npz'),ids=np.array(ids),direct_raw=directraw,oof_raw=oof,
            direct_scores=direct,oof_scores=oofscores)
        settings.append({'key':key,'ridge':ridge,'historical_direct':direct_report,'family_OOF_development':oof_report,
            'historical_gate_failures':failures,'new_failed_old_matches':int((base_hits&~hit).sum()),
            'fixed_old_failures':int((~base_hits&hit).sum())})
    chosen=min(settings,key=lambda s:(-s['family_OOF_development']['all']['winner_agreement'],
        s['family_OOF_development']['all']['normalized_order_regret_mean'],lock['ridge_values'].index(s['ridge'])))
    coefficient=np.array(read(modeldir/(chosen['key']+'-fold--1.json'))['coefficient'])
    catraw=catx[:,columns]@coefficient;catscores=m.predictions(catbase,catraw)
    np.savez_compressed(modeldir/(stage+'-catalogue.npz'),ids=np.array(catids),notes_raw=catraw,scores=catscores)
    motion,prefix,raw,delta=physical_report(private,coefficient,columns)
    gauge,gauge_pass=gauge_report(private,columns,coefficient)
    np.savez_compressed(modeldir/(stage+'-physical.npz'),raw=raw,prefix_change=delta)
    change=catscores[:,0]-catbase[:,0]
    gatepass=not chosen['historical_gate_failures'] and motion['measured_motion_gates_passed'] and not prefix['lost_positive'] and not prefix['new_negative_vs_baseline'] and gauge_pass
    result={'schema':'v56-notes-round-result-1','round':stage,'selected':chosen['key'],'actual_fits':18,'fold_coefficients_saved':15,
        'full_coefficients_saved':3,'lock_sha256':sha((HERE/(stage+'-lock.json')).read_bytes()),
        'settings':settings,'selected_result':chosen,'physical_matrix':motion,'prior_hand_recovery':prefix,'gauge_only_controls':gauge,
        'whole_timed_catalogue':{'charts':2640,'notes_decreased':int((change<0).sum()),'notes_increased':int((change>0).sum()),
            'notes_same':int((change==0).sum()),'minimum_change':float(change.min()),'maximum_change':float(change.max()),
            'other_axis_scope':'same7 offline baseline columns, not native product integration'},
        'research_gates_passed':gatepass,'product_accepted':False,
        'remaining_if_pass':'independent stored-coefficient replay, native candidate integration and full product gates required',
        'human_label_scope':'historical91 development primary relations only; no absolute score or new independent accuracy',
        'new_human_labels':0,'windows_builds':0}
    save(HERE/(stage+'-evaluation.json'),result)
    save(HERE/(stage+'-fit-ledger.json'),{'actual_fits':len(ledger),'runs':ledger})
    print(json.dumps({'round':stage,'selected':chosen['key'],'direct':chosen['historical_direct']['all'],
        'OOF':chosen['family_OOF_development']['all'],'historical_gate_failures':len(chosen['historical_gate_failures']),
        'physical_passed':motion['measured_motion_gates_passed'],'prefix_lost':prefix['lost_positive'],
        'research_gates_passed':gatepass}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path);p.add_argument('gauge_private',type=Path)
    p.add_argument('--round',choices=tuple(ROUNDS),required=True);p.add_argument('--freeze',action='store_true')
    p.add_argument('--diagnosis',default='')
    main(p.parse_args())
