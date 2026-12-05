"""Adaptive R6: closest physical function under training-family covariance."""
import argparse
from datetime import datetime,timezone
import hashlib,json,time
from pathlib import Path
import numpy as np
from scipy.optimize import minimize,LinearConstraint
import train
import metrics as m
from diagnose_r5 import constraints

HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text())

def freeze(private):
    path=HERE/'R6-lock.json'
    if path.exists():raise ValueError('R6 already frozen')
    names=['R6-protocol.json','R5-evaluation.json','R5-validation.json','adaptive_r6.py','diagnose_r5.py','train.py','metrics.py','physical.py','contracts.py','features.hpp']
    names+=['R1-R5-completion.json']
    lock={'schema':'v56-notes-adaptive-R6-lock-1','frozen_utc':datetime.now(timezone.utc).isoformat(),
        'prior_candidate_fits':78,'R6_candidate_fits':0,'planned_new_fits':6,'prior_diagnostic_LP_calls':6,
        'files_sha256':{name:sha((HERE/name).read_bytes()) for name in names},
        'input_sha256':{name:sha((private/name).read_bytes()) for name in ('role-regression.json','clock-features.jsonl.gz','matrix-features.jsonl.gz','recovery-features.jsonl.gz','gauge-controls.jsonl.gz')}}
    train.save(path,lock);print(json.dumps({'R6_frozen':True,'sha256':sha(path.read_bytes())}))

def fit(x,rows):
    matrix,lower,scale,bound=constraints(x,rows)
    center=train.PRIOR*scale/100.
    counts=__import__('collections').Counter(r['family'] for r in rows)
    weight=np.array([1./counts[r['family']] for r in rows]);weight/=weight.sum()
    # x@beta/100 = (x/scale)@theta. A common fixed100-point unit
    # preserves the function on training families without guard observations.
    z=x/scale
    gram=z.T@(weight[:,None]*z);gram=.5*(gram+gram.T)
    eigen=np.linalg.eigvalsh(gram)
    rank_tolerance=64*np.finfo(float).eps*max(1.,float(eigen[-1]))
    if eigen[0] < -rank_tolerance:raise ValueError('Training Gram is not numerically PSD')
    rank=int(np.count_nonzero(eigen>rank_tolerance))
    tie_break=1e-10*float(np.trace(gram))/64 if rank<64 else 0.
    metric=gram+tie_break*np.eye(64)
    def objective(theta):
        displacement=theta-center
        return .5*float(displacement@metric@displacement),metric@displacement
    result=minimize(objective,center.copy(),method='SLSQP',jac=True,
        bounds=[(0.,None)]*64,constraints=[LinearConstraint(matrix,lower,np.inf)],
        options={'maxiter':20000,'ftol':1e-12})
    if not result.success:raise ValueError('Constrained optimizer failed: '+str(result.message))
    violation=float(np.max(np.maximum(0.,lower-matrix@result.x)))
    if violation>1e-8:raise ValueError('Role constraint violation exceeds numerical tolerance')
    coefficient=100.*result.x/scale
    if not np.isfinite(coefficient).all() or np.any(coefficient<0):raise ValueError('Invalid fitted nonnegative coefficients')
    return coefficient,{'objective':float(result.fun),'iterations':int(result.nit),'constraint_violation':violation,
        'solver':'SLSQP','converged':bool(result.success),'solver_message':str(result.message),
        'minimum_nonnegative_coefficient':float(coefficient.min()),
        'scale':scale.tolist(),'prior':train.PRIOR.tolist(),'training_charts':len(rows),
        'physical_gram':gram.tolist(),'metric':metric.tolist(),'gram_rank':rank,'rank_tolerance':rank_tolerance,
        'gram_minimum_eigenvalue':float(eigen[0]),'gram_maximum_eigenvalue':float(eigen[-1]),
        'parameter_tie_break':tie_break,'physical_score_unit':100.,
        'training_function_change_rms_points':float(np.sqrt(np.sum(weight*(x@(coefficient-train.PRIOR))**2))),
        'training_families':len({r['family'] for r in rows}),
        'maximum_coefficient_change':float(np.max(np.abs(coefficient-train.PRIOR)))}

def main(a):
    private=a.private.resolve()
    if a.freeze:return freeze(private)
    if (HERE/'R6-evaluation.json').exists():raise ValueError('R6 already executed')
    lock=read(HERE/'R6-lock.json');lockhash=sha((HERE/'R6-lock.json').read_bytes())
    for name,digest in lock['files_sha256'].items():
        if sha((HERE/name).read_bytes())!=digest:raise ValueError('R6 source changed: '+name)
    for name,digest in lock['input_sha256'].items():
        if sha((private/name).read_bytes())!=digest:raise ValueError('R6 input changed')
    rows,ids,families,folds,x,base,groups,catids,catx,catbase=train.load(private,a.gauge_private)
    primary=m.primary_mask(rows);base_report=m.evaluate(base,rows,groups);_,base_hits=m.metrics(base,primary,families)
    modeldir=private/'models';oof=np.zeros(91);ledger=[];columns=np.arange(64)
    key='R6-physical-function'
    for held in (*range(5),-1):
        use=folds!=held if held>=0 else np.ones(91,bool)
        part=[r for r,t in zip(rows,use) if t]
        begun=datetime.now(timezone.utc).isoformat();clock=time.monotonic()
        coefficient,info=fit(x[use],part)
        elapsed=time.monotonic()-clock;completed=datetime.now(timezone.utc).isoformat()
        model={'schema':'v56-notes-function-prior-physical-coefficients-1','key':key,'held_family_fold':held,
            'coefficient':coefficient.tolist(),'columns':columns.tolist(),'intercept':0.,
            'training_ids':np.array(ids)[use].tolist(),'training_families':sorted(set(families[use])),
            'normalization':info,'product_accepted':False}
        path=modeldir/(key+f'-fold-{held}.json');train.save(path,model)
        if held>=0:oof[~use]=x[~use]@coefficient
        else:fullcoef=coefficient
        record={'round':'R6','parameter_configuration':'training-family physical-function covariance prior under uniform role inequalities',
            'held_family_fold':held,'features':64,'status':'completed','started_utc':begun,'completed_utc':completed,
            'elapsed_seconds':elapsed,'round_lock_sha256':lockhash,'model_sha256':sha(path.read_bytes()),
            **{k:v for k,v in info.items() if k not in ('scale','prior','physical_gram','metric')}}
        ledger.append(record)
        with (private/'R6-fit-ledger.jsonl').open('a') as f:f.write(json.dumps(record)+'\n')
    directraw=x@fullcoef;direct=m.predictions(base,directraw);oofscores=m.predictions(base,oof)
    np.savez_compressed(modeldir/(key+'-predictions.npz'),ids=np.array(ids),direct_raw=directraw,oof_raw=oof,direct_scores=direct,oof_scores=oofscores)
    direct_report=m.evaluate(direct,rows,groups);oof_report=m.evaluate(oofscores,rows,groups);_,hits=m.metrics(direct,primary,families)
    failures=m.gates(base_report,direct_report,base_hits,hits)
    catraw=catx@fullcoef;catscores=m.predictions(catbase,catraw);change=catscores[:,0]-catbase[:,0]
    np.savez_compressed(modeldir/(key+'-catalogue.npz'),ids=np.array(catids),notes_raw=catraw,scores=catscores)
    motion,prefix,physicalraw,prefixraw=train.physical_report(private,fullcoef,columns)
    gauge,gaugepass=train.gauge_report(private,columns,fullcoef)
    np.savez_compressed(modeldir/(key+'-physical.npz'),raw=physicalraw,prefix_change=prefixraw)
    result={'schema':'v56-notes-adaptive-R6-result-1','round':'R6','key':key,'actual_new_fits':6,'prior_round_fits':78,
        'total_actual_candidate_fits':84,'separate_diagnostic_LP_calls':6,'parameter_configurations':1,
        'historical_direct':direct_report,'family_OOF_development':oof_report,'historical_gate_failures':failures,
        'new_failed_old_matches':int((base_hits&~hits).sum()),'fixed_old_failures':int((~base_hits&hits).sum()),
        'whole_timed_catalogue':{'charts':2640,'decreased':int((change<0).sum()),'increased':int((change>0).sum()),'same':int((change==0).sum()),
            'minimum_change':float(change.min()),'maximum_change':float(change.max()),'otheraxes':'copied7 baseline columns; no native productintegration claim'},
        'physical_matrix':motion,'prior_hand_recovery':prefix,'gauge_only_controls':gauge,
        'research_gates_passed':not failures and motion['measured_motion_gates_passed'] and not prefix['lost_positive'] and not prefix['new_negative_vs_baseline'] and gaugepass,
        'product_accepted':False,'source_protocol_sha256':sha((HERE/'R6-protocol.json').read_bytes()),'lock_sha256':lockhash,
        'interpretation':'Training primary inequalities do not establish absolute radar accuracy or independent held-out improvement. Every physical and causal guard remains evaluation-only.',
        'new_human_labels':0,'windows_builds':0}
    train.save(HERE/'R6-evaluation.json',result);train.save(HERE/'R6-fit-ledger.json',{'actual_fits':6,'runs':ledger})
    print(json.dumps({'R6_completed':True,'direct':direct_report['all'],'OOF':oof_report['all'],
        'history_gates':failures,'gauge':gauge,'prefix_lost':prefix['lost_positive'],'physical_passed':motion['measured_motion_gates_passed'],'research_gates_passed':result['research_gates_passed']}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('private',type=Path);p.add_argument('gauge_private',type=Path);p.add_argument('--freeze',action='store_true');main(p.parse_args())
