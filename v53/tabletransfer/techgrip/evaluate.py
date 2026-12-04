"""가격 동결 후 원곡군 교차예측 및 기존 가림 패널을 제품 S와 같은 분모로 검산한다."""
import argparse
from collections import Counter
import csv
import io
import json
from pathlib import Path
import subprocess

import numpy as np

from fit import HERE, save, sha

AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
PRIMARY=(0,1,2,3,4,6)


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f,delimiter='\t'))


def write(path,header,data):
    tmp=path.with_suffix('.partial')
    with tmp.open('w') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n')
        w.writerow(header)
        w.writerows(data)
    tmp.replace(path)


def price(where,base,work,p):
    src=io.StringIO()
    np.savetxt(src,np.column_stack((base,work)),fmt='%.17g')
    measured=subprocess.check_output([where/'measure','--price',str(p)],input=src.getvalue(),text=True)
    result=np.fromstring(measured,sep='\n')
    np.testing.assert_allclose(result,base+work*p,rtol=0.,atol=1e-9)
    return result


def errors(values):
    v=np.asarray(values,float)
    return dict(n=len(v),mae=float(np.mean(v)),median=float(np.median(v)),p90=float(np.quantile(v,.9)),
                worst=float(np.max(v)),over100=int(sum(v>100))) if len(v) else dict(n=0)


def evaluate(where):
    frozen=json.loads((where/'frozen.json').read_bytes())
    for name,digest in frozen['input_sha256'].items():
        if sha((where if name.endswith('.tsv') else HERE)/name)!=digest:
            raise ValueError('동결 파일 변경 '+name)
    split=rows(where/'splits.tsv')
    all_work={r['md5']:float(r['work']) for r in rows(where/'features.tsv')}
    md=[r['md5'] for r in split]
    work=np.array([all_work[k] for k in md])
    base=np.array([[float(r[f's{j}']) for j in range(8)] for r in split])
    hard=np.array([float(r['abs_target_hard']) for r in split])
    published=np.array([float(r['published_ruler']) for r in split])
    mask=lambda k:np.array([r[k]=='1' for r in split])
    flags=lambda k:np.column_stack([mask(k+str(j)) for j in range(6)])
    tags,pr,se=map(flags,('tag','primary','secondary'))
    model=frozen['models']
    final=model['final']
    z=base.copy()
    z[:,1]=price(where,base[:,1],work,final['price'])
    train=mask('train')
    weak=mask('weak_tech')
    cv=np.full(len(md),np.nan)
    target=np.full(len(md),np.nan)
    for fold in range(5):
        use=train&np.array([int(r['fold'])==fold for r in split])
        fit=model[str(fold)]
        cv[use]=price(where,base[use,1],work[use],fit['price'])
        a,b=fit['scale']
        target[use]=a+b*hard[use]
    write(where/'predictions.tsv',['md5','family','fold','work','s_tech','candidate_tech','oof_tech','oof_target'],
          zip(md,[r['family'] for r in split],[r['fold'] for r in split],work,base[:,1],z[:,1],cv,target,strict=True))
    with (HERE.parent/'blind30/v53s.csv').open(encoding='utf-8-sig') as f:
        blind=list(csv.DictReader(f))
    bm=[r['MD5'] for r in blind]
    bx=np.array([[float(r[a]) for a in AXES] for r in blind])
    bz=bx.copy()
    bz[:,1]=price(where,bx[:,1],np.array([all_work[k] for k in bm]),final['price'])
    write(where/'blind30.tsv',['md5',*AXES],([k,*[f'{x:.2f}' for x in row]] for k,row in zip(bm,bz)))
    held=mask('held')
    proper=held&~mask('blind30_family')
    weak_rows=weak&(work>0)
    residual=(final['scale'][0]+final['scale'][1]*hard)-base[:,1]
    diagnostics=dict(fit_positive_work=int(weak_rows.sum()),zero_boundary_derivative=float(
        sum(-work[weak_rows]*residual[weak_rows]/np.hypot(1.,residual[weak_rows]/38.))),
        weak_average_proxy_minus_s=float(residual[weak].mean()) if weak.any() else None,
        crossfit={'S':errors(abs(base[weak,1]-target[weak])), 'candidate':errors(abs(cv[weak]-target[weak]))})
    old_review={r['md5'] for r in rows(HERE.parents[1]/'review/round1.tsv')}
    reviewed=np.isin(md,list(old_review))
    def panel(data, selection):
        six=data[:,PRIMARY]
        lead=six.argmax(1)
        r=selection&pr.any(1)&reviewed
        high=six>=.8*six.max(1,keepdims=True)
        om=np.arange(len(md))
        sp=selection&mask('special')
        arm=selection&mask('arm')
        tech_primary=r&pr[:,1]
        hit=pr[om,lead]
        pairmask=r[:,None,None]&pr[:,:,None]&se[:,None,:]
        ordered=six[:,:,None]>six[:,None,:]
        return dict(user=[int(np.sum(r&hit)),int(r.sum())],
                    user_within=[int(np.sum(r&(~pr|high).all(1)&(~high|pr|se).all(1))),int(r.sum())],
                    named_primaries_above_80pct=[int(np.sum(r&(~pr|high).all(1))),int(r.sum())],
                    named_primary_above_secondary_pairs=[int(np.sum(pairmask&ordered)),int(pairmask.sum())],
                    user_tech_primary=[int(sum(tech_primary&(lead==1))),int(tech_primary.sum())],
                    specialist=[int(np.sum(sp&tags[om,lead])),int(sp.sum())],
                    returns=[int(np.sum(arm&np.isin(lead,[3,4]))),int(arm.sum())])
    metrics={}
    for name,data in [('S',base),('candidate',z)]:
        delta=abs(data.max(1)-published)
        local=np.abs(data.max(1)-(final['scale'][0]+final['scale'][1]*hard))
        metrics[name]=dict(old_428=errors(delta[held]),outside_30_families=errors(delta[proper]),
                           local_ruler_outside_30=errors(local[proper]),
                           held_s_lead_tech=errors(delta[held&(base.argmax(1)==1)]),
                           original_panels=panel(data,np.ones(len(md),bool)),
                           panels_outside_30=panel(data,~mask('blind30_family')))
    old,new=metrics['S'],metrics['candidate']
    dev=diagnostics['crossfit']
    gate=dict(positive_price=final['price']>0., lower_oof_weak_mae=dev['candidate']['mae']<dev['S']['mae'],
              held_mae=new['old_428']['mae']<=old['old_428']['mae'], held_median=new['old_428']['median']<=old['old_428']['median'])
    gate.update({name:new['original_panels'][name][0]>=old['original_panels'][name][0]
                 for name in ('user','user_within','specialist','returns')})
    out=dict(model='S',gates=gate,candidate='techgrip',run_digest=frozen['run_digest'],configurations=1,
             hypotheses_completed=1,folds_checked=5,scale_fits=6,
             priced_optimizations=sum(v['positive_work']>0 for v in model.values()),
             price_fold_status=dict(Counter(v['price_status'] for k,v in model.items() if k!='final')),
             prices_by_fold=[model[str(f)]['price'] for f in range(5)],final_price=final['price'],
             final_scale=final['scale'],scale_chart_count=final['n_scale'],diagnosis=diagnostics,
             splits=json.loads((where/'split-summary.json').read_bytes()),metrics=metrics,
             changed_display_cells_blind30=int((np.round(bz,2)!=bx).sum()),
             changed_display_cells_all=int((np.round(z,2)!=base).sum()),
             decision='사람의 독립 TECH 검증 대기' if all(gate.values()) else '기각',measure=json.loads((where/'measure.json').read_bytes()))
    save(where/'result.json',out)
    return out


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('private_run',type=Path)
    args=a.parse_args()
    print(json.dumps(evaluate(args.private_run)['metrics']['S'],ensure_ascii=False))
