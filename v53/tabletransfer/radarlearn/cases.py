"""동결 후 일곱 실물의 계산 수치와 두 사람 판정 패널의 TECH 집계만 공개한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
V53=HERE.parents[1]
AXES=('NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN')
SIX=(0,1,2,3,4,6)
def read(p,delim='\t'):
    with p.open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f,delimiter=delim))
def load(p):
    return json.loads(p.read_bytes())
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def measure(data,fields=tuple(range(8))):
    a=np.array([v[list(fields)] for v in data])
    j=fields.index(1)
    rank=(a>a[:,j,None]).sum(1)+1
    return {'charts':len(a),'tech_top1':int((rank==1).sum()),'tech_top2':int((rank<=2).sum()),
            'tech_top3':int((rank<=3).sum())}
def diagnose(root):
    exp=root/'radarlearn-20261204';comparison=load(exp/'validation/comparison.json')
    seal=load(exp/'validation/sealed.json')
    keys=read(HERE.parent/'blind30/v53s.csv',',')
    names={int(r['번호']):r for r in keys}
    initial=root/'blind30-review-20261204/labels.json'; follow=load(root/'blind30-followup-20261204/feedback.json')
    if follow['blind_labels_sha256']!=sha(initial):raise ValueError('최초 판정 지문 오류')
    labels={r['id']:r for r in load(initial)['labels']}
    if {i:r['md5'] for i,r in labels.items()}!={i:r['MD5'] for i,r in names.items()}:raise ValueError('번호 오류')
    changed=[]
    for r in follow['changes']:
        i=r['id']
        if labels[i]['md5']!=r['md5'] or i in changed:raise ValueError('정정 번호 연결 오류')
        changed.append(i)
        if 'replace_primary' in r:labels[i]['primary']=r['replace_primary']
    eligible=[r for r in labels.values() if r['scope'] in ('overall','compound')]
    tech30=[r['md5'] for r in eligible if 'TECH' in r['primary']]
    sole30=[r['md5'] for r in eligible if r['primary']==['TECH']]
    reviewed={r['md5'] for r in read(V53/'review/round1.tsv')}
    historical=[r for r in read(root/'blind30-followup-20261204/techgrip/splits.tsv')
                if any(r['primary'+str(i)]=='1' for i in range(6)) and r['md5'] in reviewed]
    oldtech=[r['md5'] for r in historical if r['primary1']=='1']
    current={r['md5']:r['family'] for r in read(exp/'data/external/old-crosswalk.tsv')}
    id30=set(r['md5'] for r in labels.values());id97=set(r['md5'] for r in historical)
    groups=lambda md:{current[k] for k in md}
    report=dict(assessed_blind=len(labels),eligible_blind=len(eligible),historical=len(historical),
                same_md5=len(id30&id97),same_expanded_families=len(groups(id30)&groups(id97)),
                named_tech_same_md5=len(set(tech30)&set(oldtech)),named_tech_same_families=len(groups(tech30)&groups(oldtech)),
                score_source={'native':sha(root/'tabletransfer/native.tsv')},distribution={},panels={},cases=[])
    by_id={i:{'id':i,'title':names[i]['곡명과 차분'],'models':{}} for i in changed}
    for arm in comparison['tracks']:
        if arm=='S':
            vals={r['md5']:np.array([float(r['axis_'+a.lower().replace('-','')]) for a in AXES])
                  for r in read(root/'tabletransfer/native.tsv')}
        else:
            p=exp/arm/'predictions.tsv'
            if sha(p)!=seal[arm]['predictions_sha256']:raise ValueError('동결 후보 예측 지문 오류')
            vals={r['md5']:np.array([float(r[a]) for a in AXES]) for r in read(p)}
            report['score_source'][arm]=sha(p)
        if len(vals)!=6420 or vals.keys()!=current.keys():raise ValueError('6,420 모집단 오류')
        p=comparison['results'][arm]
        historic=measure([vals[k] for k in oldtech],SIX)
        if [historic['tech_top1'],len(oldtech)]!=p['historical']['all']['candidate']['user_named_tech']:
            raise ValueError('97 검산과 TECH 기준 불일치')
        report['panels'][arm]=dict(blind_named=measure([vals[k] for k in tech30]),blind_sole=measure([vals[k] for k in sole30]),
            historical_named_six=historic,historical_named_eight=measure([vals[k] for k in oldtech]),
            blind_all=p['blind30']['candidate']['revised_explicit']['hits_and_denominators']['주축_또는_결합'],
            historical_all=p['historical']['all']['candidate']['user_top1'])
        a=np.array(list(vals.values()));t=a[:,1];other=np.delete(a,1,axis=1).max(1);gap=t-other
        report['distribution'][arm]=dict(n=len(a),tech_sole_lead=int((gap>0).sum()),tech_tied_lead=int((gap==0).sum()),
                    tech_only_above_eighty_percent=int((other<.8*t).sum()),tech_lead_by_at_least_100=int((gap>=100).sum()),
                    tech_ge1000=int((t>=1000).sum()),tech_ge1500=int((t>=1500).sum()),
                    tech_ge1000_and_lead=int(((t>=1000)&(gap>=0)).sum()),tech_ge1500_and_lead=int(((t>=1500)&(gap>=0)).sum()),
                    tech_median=float(np.median(t)),tech_p95=float(np.quantile(t,.95)),tech_p99=float(np.quantile(t,.99)),tech_max=float(t.max()))
        for i,r in by_id.items():
            scores=vals[names[i]['MD5']];top=float(scores.max());ordered=np.sort(scores)
            r['models'][arm]=dict(leaders=[a for a,v in zip(AXES,scores) if v==top],leader_points=top,
                 lead_over_second=float(top-ordered[-2]),TECH=float(scores[1]),JACK=float(scores[3]),DELAY=float(scores[2]),
                 tech_rank=int((scores>scores[1]).sum()+1),
                 tech_over_strongest_other=float(scores[1]-np.delete(scores,1).max()))
    report['cases']=list(by_id.values())
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);a=p.parse_args()
    print(json.dumps(diagnose(a.private),indent=2,ensure_ascii=False,allow_nan=False))
