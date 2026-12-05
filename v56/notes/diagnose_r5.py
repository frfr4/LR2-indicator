"""Capacity and source-event diagnosis before adaptive R5; no candidate fit."""
import argparse,hashlib,json,time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
import train
import metrics as m

HERE=Path(__file__).resolve().parent
def constraints(x,rows):
    primary=m.primary_mask(rows);baseline=np.array([r['baseline'] for r in rows])[:,m.COLS]
    positive=primary[:,0];bound=np.zeros(len(rows))
    for i in range(len(rows)):
        selected=(~primary[i]) if positive[i] else primary[i].copy();selected[0]=False
        bound[i]=max(1.,float(baseline[i,selected].max()))
    sign=np.where(positive,1.,-1.)
    scale=np.sqrt(np.mean(x*x,axis=0));scale=np.where(scale>1e-12,scale,1.)
    matrix=sign[:,None]*(100.*x/scale/bound[:,None]);lower=sign+.01
    return matrix,lower,scale,bound

def composition(line):
    tokens=line.split();n=int(tokens[74]);pairs=tokens[75:75+2*n]
    times=np.array([int(t) for t in pairs[::2]],float)*1e-6
    masks=[int(k) for k in pairs[1::2]]
    width=np.array([k.bit_count() for k in masks]);gap=np.diff(times)
    counts={'rows':n,'heads':int(width.sum()),'single_rows':int((width==1).sum()),'two_key_rows':int((width==2).sum()),'wide_rows':int((width>=3).sum()),
        'single_disjoint_transitions':0,'chord_fresh_attacks':0,'disjoint_chord_followers':0,'same_mask_repeats':0,'js_triplets':0,'hs_triplets':0,'mixed_width_changes':0}
    for i in range(1,n):
        old,now=masks[i-1],masks[i];w,pw=width[i],width[i-1]
        counts['single_disjoint_transitions']+=int(w==pw==1 and not(now&old))
        counts['chord_fresh_attacks']+=int(w>=2 and bool(now&~old))
        counts['disjoint_chord_followers']+=int(w==1 and pw>=2 and not(now&old))
        counts['same_mask_repeats']+=int(now==old)
        counts['mixed_width_changes']+=int(w!=pw)
        if i>=2:
            ow=width[i-2]
            counts['js_triplets']+=int((w==2 and pw==1 and ow==2)or(w==1 and pw==2 and ow==1))
            counts['hs_triplets']+=int((w>=3 and pw==1 and ow>=3)or(w==1 and pw>=3 and ow==1))
    counts['median_gap_seconds']=float(np.median(gap));counts['p10_gap_seconds']=float(np.quantile(gap,.1));counts['duration_seconds']=float(times[-1]-times[0])
    return counts

def main(a):
    rows,ids,families,folds,x,base,groups,_,_,_=train.load(a.private,a.gauge_private)
    reports=[];lpdir=a.private/'R5-feasibility';lpdir.mkdir(exist_ok=True)
    for held in (-1,0,1,2,3,4):
        use=folds!=held if held>=0 else np.ones(91,bool)
        part=[r for r,t in zip(rows,use) if t];matrix,lower,scale,bound=constraints(x[use],part)
        begun=datetime.now(timezone.utc).isoformat();clock=time.monotonic()
        solved=linprog(np.zeros(64),A_ub=-matrix,b_ub=-lower,bounds=(0,None),method='highs')
        record={'held_family_fold':held,'training_charts':int(use.sum()),'training_families':len(set(families[use])),
            'started_utc':begun,'elapsed_seconds':time.monotonic()-clock,'status':int(solved.status),'feasible':bool(solved.success),'message':str(solved.message),
            'minimum_constraint_slack':float(np.min(matrix@solved.x-lower)) if solved.success else None,
            'purpose':'feasibility only; optimizer work counted separately, no chosen predictor or evaluation using LP solution'}
        reports.append(record)
        np.savez_compressed(lpdir/f'fold-{held}.npz',ids=np.array(ids)[use],scale=scale,primal=solved.x if solved.success else np.array([]))
    primary=m.primary_mask(rows);_,hit=m.metrics(base,primary,families)
    persistent=np.ones(91,bool)
    for stage in ('R1','R2','R3','R4'):
        selected=train.read(HERE/(stage+'-evaluation.json'))['selected']
        with np.load(a.private/'models'/(selected+'-predictions.npz')) as b:
            _,now=m.metrics(b['direct_scores'],primary,families);persistent&=hit&~now
    needed=set(np.array(ids)[(~hit)|persistent]);source={}
    with (a.gauge_private/'prepared/clocks').open() as f:
        for line in f:
            md=line.split(None,1)[0]
            if md in needed:source[md]=composition(line)
    if set(source)!=needed:raise ValueError('Missing diagnostic clock')
    private={'persistent_new_failures':[{'id':md,'primary':r['primary'],'family':r['family'],'composition':source[md]} for md,r,h in zip(ids,rows,persistent) if h],
        'old_misses':[{'id':md,'primary':r['primary'],'family':r['family'],'composition':source[md]} for md,r,h in zip(ids,rows,hit) if not h]}
    train.save(a.private/'R5-event-diagnosis.json',private)
    aggregate={}
    for label,values in private.items():
        aggregate[label]={'charts':len(values),'source_clock_measurements':{k:{'minimum':min(r['composition'][k] for r in values),'maximum':max(r['composition'][k] for r in values)} for k in values[0]['composition']}}
    report={'schema':'v56-notes-R5-prefit-diagnosis-1','candidate_fits_before':72,'LP_feasibility_calls':6,'new_candidate_fits':0,
        'all91_scope':'selection-exposed historical developmental diagnosis; not a holdout accuracy result',
        'feature_dimensions':64,'same_uniform_role_margin':.01,'nonnegative_coefficients':True,'feasibility':reports,
        'source_event_composition':aggregate,'no_individual_labels_or_predictions_published':True,
        'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    train.save(HERE/'R5-diagnosis.json',report);print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('private',type=Path);p.add_argument('gauge_private',type=Path);main(p.parse_args())
