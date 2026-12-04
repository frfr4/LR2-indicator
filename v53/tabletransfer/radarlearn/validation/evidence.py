"""명시한 양성 축만 사용해 S와 동결 후보를 동일 원곡에서 짝지어 비교한다."""
from collections import defaultdict
import numpy as np

AXES = ('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')


def paired(base, model, families):
    if len(families)==0:
        return {'charts':0,'families':0}
    base,model=np.asarray(base,float),np.asarray(model,float)
    unique,group=np.unique(families,return_inverse=True)
    count=np.bincount(group)
    diff=np.bincount(group,weights=model-base)/count
    ci=None
    if len(unique)>=2:
        rng=np.random.default_rng(53041)
        means=np.concatenate([diff[rng.integers(len(diff),size=(100,len(diff)))].mean(1) for _ in range(20)])
        ci=np.quantile(means,[.025,.975]).tolist()
    return {'charts':len(base),'families':len(unique),'S_chart_mean':float(base.mean()),
            'candidate_chart_mean':float(model.mean()),'family_delta':float(diff.mean()),
            'family_delta_bootstrap_95':ci}


def scores(v, known):
    # 각 명시 축의 공동순위. 다른 축에 붙지 않은 말은 음성이 아니다.
    ranks=np.array([1+np.sum(v>v[j]) for j in known])
    return (float(np.any(ranks==1)),float(np.mean(ranks<=3)),float(np.mean(1./ranks)))


def compare_labels(rows, base, model, family):
    labels=defaultdict(lambda:defaultdict(set))
    contexts=0
    for r in rows:
        if r['axis'] not in AXES or r['evidence']=='context':
            contexts+=1
            continue
        if r['evidence'] not in ('primary','positive','mention'):
            raise ValueError('알 수 없는 표식 근거 '+r['evidence'])
        if r['md5'] not in base:
            raise ValueError('제품 S가 없는 차분 표식')
        labels[r['evidence']][r['md5']].add(AXES.index(r['axis']))
    result={}
    for kind in ('primary','positive','mention'):
        groups=labels[kind]
        by_axis={}
        for index,name in enumerate((*AXES,'all')):
            items=[(k,axes if name=='all' else {index}) for k,axes in sorted(groups.items())
                   if name=='all' or index in axes]
            g=[family[k] for k,_ in items]
            if not items:
                by_axis[name]={'charts':0,'families':0}
                continue
            a=np.array([scores(base[k],s) for k,s in items])
            b=np.array([scores(model[k],s) for k,s in items])
            by_axis[name]={m:paired(a[:,j],b[:,j],g) for j,m in enumerate(
                ('any_named_first','fraction_named_top3','mean_reciprocal_named_rank'))}
        result[kind]=by_axis
    return {'context_rows_excluded':contexts,'by_evidence_and_axis':result}
