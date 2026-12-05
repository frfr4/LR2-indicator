"""Replay the six constrained models and their train-only primal constraints."""
import argparse,hashlib,json
from datetime import datetime
from pathlib import Path
import numpy as np
import train
import metrics as m
from diagnose_r5 import constraints
HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text())
def main(a):
    rows,ids,families,folds,x,base,groups,catids,catx,catbase=train.load(a.private,a.gauge_private)
    lock=read(HERE/'R5-lock.json');result=read(HERE/'R5-evaluation.json');ledger=read(HERE/'R5-fit-ledger.json')['runs']
    lockhash=sha((HERE/'R5-lock.json').read_bytes())
    if len(ledger)!=6 or {r['held_family_fold'] for r in ledger}!={-1,0,1,2,3,4}:raise ValueError('Six actual fits missing')
    for name,digest in lock['files_sha256'].items():
        if sha((HERE/name).read_bytes())!=digest:raise ValueError('Adaptive source changed')
    for name,digest in read(HERE/'R1-R4-completion.json')['files_sha256'].items():
        if sha((HERE/name).read_bytes())!=digest:raise ValueError('Original72 snapshot changed')
    for name,digest in lock['input_sha256'].items():
        if sha((a.private/name).read_bytes())!=digest:raise ValueError('Adaptive input changed')
    key=result['key'];modeldir=a.private/'models';oof=np.zeros(91);worst_constraint=0.;max_scale_error=0.
    for held in (*range(5),-1):
        path=modeldir/(key+f'-fold-{held}.json');model=read(path)
        item=next(r for r in ledger if r['held_family_fold']==held)
        if sha(path.read_bytes())!=item['model_sha256'] or item['round_lock_sha256']!=lockhash:raise ValueError('Fitted model fingerprint differs')
        if not datetime.fromisoformat(lock['frozen_utc'])<=datetime.fromisoformat(item['started_utc'])<=datetime.fromisoformat(item['completed_utc']):raise ValueError('Fit preceded frozen protocol')
        use=folds!=held if held>=0 else np.ones(91,bool);part=[r for r,t in zip(rows,use) if t]
        if model['training_ids']!=np.array(ids)[use].tolist() or model['training_families']!=sorted(set(families[use])):raise ValueError('Training rows differ')
        if held>=0 and set(families[use])&set(families[~use]):raise ValueError('Family boundary leak')
        matrix,lower,scale,bound=constraints(x[use],part)
        coefficient=np.array(model['coefficient']);theta=coefficient*scale/100.
        if coefficient.shape!=(64,) or not np.isfinite(coefficient).all() or np.any(coefficient<0):raise ValueError('Invalid coefficients')
        violation=float(np.max(np.maximum(0.,lower-matrix@theta)));worst_constraint=max(worst_constraint,violation)
        if violation>1e-8:raise ValueError('Stored coefficients violate training inequalities')
        scale_error=float(np.max(np.abs(scale-np.array(model['normalization']['scale']))));max_scale_error=max(max_scale_error,scale_error)
        if scale_error>1e-9:raise ValueError('Normalization is not training-only')
        if held>=0:oof[~use]=x[~use]@coefficient
        else:fullcoef=coefficient
    raw=x@fullcoef;catraw=catx@fullcoef
    with np.load(modeldir/(key+'-predictions.npz')) as b:
        if b['ids'].tolist()!=ids:raise ValueError('Role row order differs')
        direct_error=float(np.max(np.abs(raw-b['direct_raw'])));oof_error=float(np.max(np.abs(oof-b['oof_raw'])))
        if not np.array_equal(m.predictions(base,raw),b['direct_scores']) or not np.array_equal(m.predictions(base,oof),b['oof_scores']):raise ValueError('Displayed replay differs')
        if m.evaluate(b['direct_scores'],rows,groups)!=result['historical_direct'] or m.evaluate(b['oof_scores'],rows,groups)!=result['family_OOF_development']:raise ValueError('Role metrics differ')
    with np.load(modeldir/(key+'-catalogue.npz')) as b:
        if b['ids'].tolist()!=catids:raise ValueError('Catalogue row order differs')
        cat_error=float(np.max(np.abs(catraw-b['notes_raw'])))
        if not np.array_equal(m.predictions(catbase,catraw),b['scores']):raise ValueError('Catalogue display differs')
    if max(direct_error,oof_error,cat_error)>1e-9:raise ValueError('Raw replay differs')
    motion,prefix,physicalraw,prefixraw=train.physical_report(a.private,fullcoef,np.arange(64))
    gauge,gaugepass=train.gauge_report(a.private,np.arange(64),fullcoef)
    if motion!=result['physical_matrix'] or prefix!=result['prior_hand_recovery'] or gauge!=result['gauge_only_controls']:raise ValueError('Guard replay differs')
    with np.load(modeldir/(key+'-physical.npz')) as b:
        if np.max(np.abs(b['raw']-physicalraw))>1e-9 or np.max(np.abs(b['prefix_change']-prefixraw))>1e-9:raise ValueError('Physical raw replay differs')
    report={'schema':'v56-notes-R5-coefficient-audit-1','adaptive_candidate_fits':6,'initial_candidate_fits':72,
        'total_candidate_fits':78,'separate_diagnostic_LP_calls':6,'total_optimizer_calls':84,
        'all6constrained_coefficients_saved_and_replayed':True,'all_original72_files_unchanged':True,
        'training_only_normalization_max_error':max_scale_error,'training_constraints_max_primal_violation':worst_constraint,
        'direct_raw_replay_max_error':direct_error,'OOF_raw_replay_max_error':oof_error,'catalogue_raw_replay_max_error':cat_error,
        'all_guard_aggregates_replayed':True,'folds_disjoint':True,'all_fits_after_lock':True,
        'same91roles_and2640catalogue':True,'new_model_fits_during_validation':0,
        'source_sha256':sha(Path(__file__).read_bytes()),'product_accepted':False,'native_product_integration':False}
    train.save(HERE/'R5-validation.json',report)
    train.save(HERE/'fit-ledger-total.json',{'schema':'v56-notes-total-ledger-1','candidate_fits':78,'family_OOF':65,'full_role_fits':13,
        'substantive_learning_rounds':5,'parameter_configurations':13,'LP_diagnostic_calls':6,'total_optimizer_calls':84,
        'initial72_ledger_sha256':sha((HERE/'fit-ledger.json').read_bytes()),'adaptive6_ledger_sha256':sha((HERE/'R5-fit-ledger.json').read_bytes()),
        'diagnostic6_ledger_sha256':sha((HERE/'R5-diagnosis.json').read_bytes()),'validation_fits':0})
    print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('private',type=Path);p.add_argument('gauge_private',type=Path);main(p.parse_args())
