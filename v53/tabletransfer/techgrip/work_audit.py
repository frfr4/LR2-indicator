"""학습 후 원시 비용을 동등한 S 최고축·JACK 및 과거 명시 판정과 비교한다."""
import argparse
import csv
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr

from evaluate import AXES, rows
from fit import HERE, save


def summarize(values):
    return dict(n=len(values),median=float(np.median(values)),min=float(min(values)),max=float(max(values))) if len(values) else dict(n=0)


def run(where):
    if not (where/'result.json').is_file(): raise RuntimeError('동결 후 실행')
    a=rows(where/'splits.tsv')
    values={r['md5']:float(r['work']) for r in rows(where/'features.tsv')}
    old=np.array([values[r['md5']] for r in a])
    base=np.array([[float(r[f's{j}']) for j in range(8)] for r in a])
    reviewed={r['md5'] for r in rows(HERE.parents[1]/'review/round1.tsv')}
    positive= np.array([r['primary1']=='1' and r['md5'] in reviewed for r in a])
    named_other=np.array([any(r['primary'+str(i)]=='1' for i in (0,2,3,4,5)) and r['md5'] in reviewed for r in a]) & ~positive
    no_blind=np.array([r['blind30_family']=='0' for r in a])
    brackets={}
    for label,grp in [('all',np.ones(len(a),bool)),('panel_excluding_30',no_blind),
                      ('development',np.array([r['train']=='1' for r in a]))]:
        hi=old[grp&positive]
        other=old[grp&named_other]
        brackets[label]=dict(historical_primary_tech=summarize(hi),historical_named_other=summarize(other),
                             positive_higher_fraction=(float(((hi[:,None]>other)+.5*(hi[:,None]==other)).mean()) if len(hi) and len(other) else None))
    with (HERE.parent/'blind30/v53s.csv').open(encoding='utf-8-sig') as f:
        blinded=list(csv.DictReader(f))
    blindwork=np.array([values[r['MD5']] for r in blinded])
    cases=[]
    for rec,work in zip(blinded,blindwork,strict=True):
        scores=np.array([float(rec[a]) for a in AXES])
        # Use distance in S points, no axis judgment or new feature can affect matching.
        distance=np.hypot(base.max(1)-scores.max(),base[:,3]-scores[3])
        peers=[]
        used=set()
        for j in sorted(np.flatnonzero(no_blind),key=lambda j:(distance[j],a[j]['md5'])):
            family=a[j]['family']
            if family in used: continue
            peers.append(j)
            used.add(family)
            if len(peers)==5: break
        cases.append(dict(n=int(rec['번호']),md5=rec['MD5'],work=work,rank_30=int(1+sum(blindwork>work)),
                          s_peak=scores.max(),s_jack=scores[3],s_tech=scores[1],
                          peers=summarize(old[peers]),peer_distances=distance[peers].tolist(),
                          peers_lower=int(sum(old[peers]<work)),peer_md5=[a[i]['md5'] for i in peers]))
    report=dict(work_all=summarize(old),nonzero_work=int(sum(old>0.)),s_tech_rho=float(spearmanr(old,base[:,1]).statistic),
                s_peak_rho=float(spearmanr(old,base.max(1)).statistic),named_panels=brackets,
                direction_source='기존 공개 주축에서 명시된 차분만 비교하며 미언급을 음성으로 세지 않음')
    save(where/'raw_work_audit.json',dict(report=report,cases=cases))
    save(where/'raw_work_aggregate.json',report)
    for r in cases:
        if r['n'] in (12,14,22,23,25):
            print(r['n'],r['work'],r['rank_30'],r['peers']['median'],r['peers_lower'],r['peer_distances'][-1])
    print(report)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private_run',type=Path)
    run(p.parse_args().private_run)
