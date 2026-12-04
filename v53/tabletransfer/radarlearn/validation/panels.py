"""기존 428개와 사람이 명시한 주축·공동주축·부축을 고정 분모에서 검산한다."""
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path
import runpy

import numpy as np
from evidence import AXES, paired

HERE=Path(__file__).resolve().parent
V53=HERE.parents[2]
REVIEW=runpy.run_path(str(V53/'tabletransfer/blind30/review.py'))
SIX=[0,1,2,3,4,6]


def per_error(v):
    v=np.asarray(v)
    if not len(v):
        return {'charts':0}
    return {'charts':len(v),'mae':float(v.mean()),'median':float(np.median(v)),
            'p90':float(np.quantile(v,.9)),'worst':float(v.max()),'over100':int(sum(v>100.))}


def peak(reference, base, candidate, family):
    md=sorted(reference)
    y=np.array([reference[k] for k in md])
    a=abs(np.array([base[k].max() for k in md])-y)
    b=abs(np.array([candidate[k].max() for k in md])-y)
    return {'S':per_error(a),'candidate':per_error(b),'mae_comparison':paired(a,b,[family[k] for k in md])}


def historical(old, base, candidate, family):
    with (V53/'review/round1.tsv').open() as f:
        reviewed={r['md5'] for r in csv.DictReader(f,delimiter='\t')}
    result={}
    for title,rows in [('all',old),('outside_blind_families',[r for r in old if r['blind30_family']=='0'])]:
        md=[r['md5'] for r in rows]
        flag=lambda name:np.array([r[name]=='1' for r in rows])
        primary,secondary,tags=[np.stack([flag(prefix+str(i)) for i in range(6)],axis=1)
                                for prefix in ('primary','secondary','tag')]
        expert=flag('special')
        arm=flag('arm')
        human=primary.any(1)&np.isin(md,list(reviewed))
        res={}
        for name,pred in [('S',base),('candidate',candidate)]:
            vals=np.asarray([pred[k][SIX] for k in md])
            leader=vals.argmax(1)
            high=vals>=.8*vals.max(1,keepdims=True)
            hit=primary[np.arange(len(md)),leader]
            count=lambda accepted,mask:[int(sum(accepted&mask)),int(sum(mask))]
            pair=human[:,None,None]&primary[:,:,None]&secondary[:,None,:]
            res[name]={'user_top1':count(hit,human),'user_named_tech':count(leader==1,human&primary[:,1]),
                       'user_legacy_range':count((~primary|high).all(1)&(~high|primary|secondary).all(1),human),
                       'user_named_high':count((~primary|high).all(1),human),
                       'primary_above_secondary_pairs':[int(np.sum(pair&(vals[:,:,None]>vals[:,None,:]))),int(pair.sum())],
                       'specialist_top1':count(tags[np.arange(len(md)),leader],expert),
                       'jack_or_chord':count(np.isin(leader,[3,4]),arm)}
            res[name]['specialist_by_axis']={AXES[a]:count(leader==j,expert&tags[:,j]) for j,a in enumerate(SIX)}
        res['peak']=peak({r['md5']:float(r['published_ruler']) for r in rows if r['held']=='1'},
                         base,candidate,family)
        result[title]=res
    return result


def blind(private, base, candidate, family):
    initial=private/'blind30-review-20261204/labels.json'
    feedback=json.loads((private/'blind30-followup-20261204/feedback.json').read_bytes())
    assert feedback['blind_labels_sha256']==hashlib.sha256(initial.read_bytes()).hexdigest()
    original=json.loads(initial.read_bytes())['labels']
    revised=deepcopy(original)
    allowed={}
    for change in feedback['changes']:
        idx=change['id']
        row=revised[idx-1]
        assert row['id']==idx and row['md5']==change['md5']
        for role in ('primary','secondary'):
            if 'replace_'+role in change:
                row[role]=change['replace_'+role]
        if 'acceptable_leader' in change:
            allowed[idx]=set(change['acceptable_leader'])
    result={}
    comparisons={}
    for name,model in [('S',base),('candidate',candidate)]:
        scores={r['md5']:dict(zip(AXES,model[r['md5']],strict=True)) for r in original}
        initial_summary,initial_rows=REVIEW['score'](original,scores)
        result[name]={'initial':initial_summary}
        summary,details=REVIEW['score'](revised,scores)
        comparisons[name]={k:[r['hit'] for r in rows if 'hit' in r] for k,rows in
                            [('initial',initial_rows),('revised_explicit',details)]}
        strict,total=summary['hits_and_denominators']['주축_또는_결합']
        additions=0
        for r in details:
            if r['id'] in allowed and not r['hit'] and allowed[r['id']]&set(r['winners']):
                k=revised[r['id']-1]['md5']
                # 실제 허용한 S 표시의 모든 축 점수가 그대로인 경우에만 센다.
                additions+=all(f'{x:.2f}'==f'{y:.2f}' for x,y in zip(model[k],base[k],strict=True))
        result[name]['revised_explicit']=summary
        result[name]['with_permission_on_identical_display']=[strict+additions,total]
    g=[family[r['md5']] for r in original if r['scope'] in ('overall','compound')]
    result['paired']={k:paired(vals,comparisons['candidate'][k],g) for k,vals in comparisons['S'].items()}
    return result
