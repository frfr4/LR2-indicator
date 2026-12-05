"""Replay all saved coefficients, without fitting or changing selection."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib,json
from pathlib import Path
import numpy as np
import train
import metrics as m

HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda p:json.loads(p.read_text())

def main(a):
    rows,ids,families,folds,x,base,groups,catids,catx,catbase=train.load(a.private,a.gauge_private)
    modeldir=a.private/'models';all_ledger=[];all_settings=[];max_direct=0.;max_oof=0.;max_catalogue=0.
    for stage in ('R1','R2','R3','R4'):
        lock=read(HERE/(stage+'-lock.json'));result=read(HERE/(stage+'-evaluation.json'))
        lockhash=sha((HERE/(stage+'-lock.json')).read_bytes())
        if lockhash!=result['lock_sha256']:raise ValueError('Lock checksum differs')
        for name,digest in lock['source_sha256'].items():
            if sha((HERE/name).read_bytes())!=digest:raise ValueError('Executed source changed: '+name)
        for name,digest in lock['input_sha256'].items():
            if sha((a.private/name).read_bytes())!=digest:raise ValueError('Frozen private input changed')
        ledger=read(HERE/(stage+'-fit-ledger.json'))['runs'];all_ledger.extend(ledger)
        expected={(ridge,fold) for ridge in lock['ridge_values'] for fold in (-1,0,1,2,3,4)}
        if {(r['ridge'],r['held_family_fold']) for r in ledger}!=expected or len(ledger)!=18:raise ValueError('Actual fit ledger incomplete')
        for item in ledger:
            if not datetime.fromisoformat(lock['frozen_utc'])<=datetime.fromisoformat(item['started_utc'])<=datetime.fromisoformat(item['completed_utc']):raise ValueError('Fit preceded freeze')
            if item['round_lock_sha256']!=lockhash:raise ValueError('Fit did not use frozen round')
        columns=np.array(lock['features'])
        for setting in result['settings']:
            key=setting['key'];oof=np.zeros(91)
            for held in (*range(5),-1):
                path=modeldir/(key+f'-fold-{held}.json');model=read(path)
                record=next(r for r in ledger if r['ridge']==setting['ridge'] and r['held_family_fold']==held)
                if sha(path.read_bytes())!=record['model_sha256']:raise ValueError('Fitted coefficient changed')
                use=folds!=held if held>=0 else np.ones(91,bool)
                if model['training_ids']!=np.array(ids)[use].tolist() or model['training_families']!=sorted(set(families[use])):raise ValueError('Fold identity mismatch')
                if held>=0 and set(families[use])&set(families[~use]):raise ValueError('Family leak')
                if model['columns']!=columns.tolist() or model['intercept']!=0 or model['product_accepted']:raise ValueError('Saved model contract changed')
                coefficient=np.array(model['coefficient'])
                if coefficient.shape!=(len(columns),) or not np.isfinite(coefficient).all() or np.any(coefficient<0):raise ValueError('Invalid saved coefficient')
                scale=np.sqrt(np.mean(x[use][:,columns]**2,axis=0));scale=np.where(scale>1e-12,scale,1.)
                if np.max(np.abs(scale-np.array(model['normalization']['scale'])))>1e-9:raise ValueError('Training-only normalization differs')
                if held>=0:oof[~use]=x[~use][:,columns]@coefficient
                else:fullcoef=coefficient
            directraw=x[:,columns]@fullcoef
            with np.load(modeldir/(key+'-predictions.npz')) as bundle:
                if bundle['ids'].tolist()!=ids:raise ValueError('Saved prediction row order changed')
                max_direct=max(max_direct,float(np.max(np.abs(bundle['direct_raw']-directraw))))
                max_oof=max(max_oof,float(np.max(np.abs(bundle['oof_raw']-oof))))
                if not np.array_equal(bundle['direct_scores'],m.predictions(base,directraw)) or not np.array_equal(bundle['oof_scores'],m.predictions(base,oof)):raise ValueError('Saved display differs')
                if m.evaluate(bundle['direct_scores'],rows,groups)!=setting['historical_direct'] or m.evaluate(bundle['oof_scores'],rows,groups)!=setting['family_OOF_development']:raise ValueError('Stored metric differs')
            catraw=catx[:,columns]@fullcoef;catscores=m.predictions(catbase,catraw)
            np.savez_compressed(modeldir/(key+'-catalogue.npz'),ids=np.array(catids),notes_raw=catraw,scores=catscores)
            if key==result['selected']:
                with np.load(modeldir/(stage+'-catalogue.npz')) as bundle:
                    max_catalogue=max(max_catalogue,float(np.max(np.abs(bundle['notes_raw']-catraw))))
                    if not np.array_equal(bundle['scores'],catscores):raise ValueError('Selected catalogue changed')
            motion,prefix,physicalraw,prefixraw=train.physical_report(a.private,fullcoef,columns)
            gauge,gaugepass=train.gauge_report(a.private,columns,fullcoef)
            np.savez_compressed(modeldir/(key+'-physical.npz'),raw=physicalraw,prefix_change=prefixraw)
            changes=catscores[:,0]-catbase[:,0]
            all_settings.append({'round':stage,'key':key,'selected':key==result['selected'],
                'historical_gate_failures':setting['historical_gate_failures'],
                'historical_winner_agreement':setting['historical_direct']['all']['winner_agreement'],
                'family_OOF_winner_agreement':setting['family_OOF_development']['all']['winner_agreement'],
                'new_failed_old_matches':setting['new_failed_old_matches'],'fixed_old_failures':setting['fixed_old_failures'],
                'catalogue':{'charts':2640,'decreased':int((changes<0).sum()),'increased':int((changes>0).sum()),
                    'same':int((changes==0).sum()),'minimum_change':float(changes.min()),'maximum_change':float(changes.max())},
                'physical_matrix':motion,'prefix':prefix,'gauge_only_controls':gauge,
                'research_gates_passed':not setting['historical_gate_failures'] and motion['measured_motion_gates_passed'] and not prefix['lost_positive'] and not prefix['new_negative_vs_baseline'] and gaugepass,
                'product_accepted':False})
    if len(all_ledger)!=72 or len(all_settings)!=12:raise ValueError('Complete execution count differs')
    if max(max_direct,max_oof,max_catalogue)>1e-9:raise ValueError('Saved predictions not reproduced')
    train.save(HERE/'fit-ledger.json',{'schema':'v56-notes-fit-ledger-1','actual_optimizer_calls':72,
        'family_OOF_fits':60,'whole_role_fits':12,'parameter_configurations':12,'substantive_rounds':4,
        'optimizer_iterations_not_counted_as_fits':True,'new_fits_during_validation':0,'runs':all_ledger})
    train.save(HERE/'all-settings-evaluation.json',{'schema':'v56-notes-all-settings-1','settings':all_settings,
        'full2640catalogues_recomputed':12,'new_fits_during_validation':0,'selected_round_models_unchanged':True})
    report={'schema':'v56-notes-saved-coefficient-audit-1','actual_fits':72,'all72coefficients_saved_and_replayed':True,
        'OOF_models':60,'full_models':12,'same_role_rows':91,'confirmed_families':87,
        'training_normalization_from_train_only':True,'fold_boundary_disjoint':True,'all_fits_after_frozen_locks':True,
        'direct_raw_max_replay_difference':max_direct,'OOF_raw_max_replay_difference':max_oof,
        'selected_catalogue_raw_max_replay_difference':max_catalogue,'all12catalogues_recomputed':2640,
        'historical_gate_passing_settings':sum(not r['historical_gate_failures'] for r in all_settings),
        'all_research_gate_passing_settings':sum(r['research_gates_passed'] for r in all_settings),
        'validation_additional_fits':0,'new_human_labels':0,'native_product_integration':False,'windows_builds':0,
        'executed_train_source_sha256':sha((HERE/'train.py').read_bytes()),'validation_source_sha256':sha(Path(__file__).read_bytes())}
    train.save(HERE/'validation.json',report);print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('gauge_private',type=Path);main(p.parse_args())
