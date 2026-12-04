"""두 계열 및 전수 예측 동결을 확인한 뒤 출처별 역할 집계만 공개한다."""
import argparse
import csv
import json
from pathlib import Path
from build import HERE,read,sha

KINDS=("short_explicit","counted_four_plus","long_explicit","anchor_rehit_explicit","alternating_short_explicit","count_range_unspecified")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path);ap.add_argument('--save',action='store_true')
    a=ap.parse_args();p=a.private.resolve();study=p/'jackruns-20261204'
    stamps={}
    for track in ('model','alternation'):
        d=study/track; stamp={}; frozen=d/'frozen.json'
        if not json.loads(frozen.read_bytes()):raise ValueError("빈 동결 계수")
        stamp['frozen']=sha(frozen)
        for f,n in [('predictions.tsv',6420),('external-predictions.tsv',768)]:
            with (d/f).open() as src:
                rr=csv.DictReader(src,delimiter='\t')
                ids=[r['md5'] for r in rr]
            if len(ids)!=len(set(ids)) or len(ids)!=n:raise ValueError(f"{track}/{f} 불완전")
            stamp[f]=sha(d/f)
        stamps[track]=stamp
    s=p/'radarlearn-20261204/jackruns/sources'
    reports={}
    for f in sorted((s/'sealed-v3').glob('*.json')):
        r=json.loads(f.read_bytes())
        reports[f.stem]=dict(charts=r['charts'],families=r['families'],declared_charts={k:r['distinct_charts_by_kind'].get(k,0) for k in KINDS},
                             explicit_counts=r['exact_hits_charts'],labels_sha256=r['labels_sha256'])
    assert sum(r['charts'] for r in reports.values())+2067==7188
    report=dict(cohorts=reports,models=stamps)
    add=json.loads((s/'additional/summary.json').read_bytes())
    assert (add['confirmed_sp7'],add['disjoint_charts'],add['disjoint_families'])==(48,13,13)
    for f,data in [('role-summary.json',report),('additional-summary.json',add)]:
        path=HERE/f
        if a.save:path.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
        elif json.loads(path.read_bytes())!=data:raise ValueError(f"공개 집계 불일치 {f}")
    print('동결 두 계열·7,188차분·추가 13신곡군 대조 통과')


if __name__=='__main__':main()
