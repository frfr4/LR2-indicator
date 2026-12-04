"""동결 두 점수표에서 8축 주축이 TECH로 바뀐 수 및 반대 전환을 집계한다."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from data import AXES,NATIVE,write


def read(path,cols):
    with path.open() as f:
        return {r['md5']:tuple(float(r[c]) for c in cols) for r in csv.DictReader(f,delimiter='\t')}


def compare(base,candidate):
    records={'gained_previous_leader':Counter(),'lost_new_leader':Counter()}
    old_cnt=new_cnt=0
    for k,s in base.items():
        z=candidate[k]
        olds=[AXES[j] for j,v in enumerate(s) if v==max(s)]
        news=[AXES[j] for j,v in enumerate(z) if v==max(z)]
        had,has='TECH' in olds,'TECH' in news
        old_cnt+=had;new_cnt+=has
        if has and not had:records['gained_previous_leader']['+'.join(olds)]+=1
        if had and not has:records['lost_new_leader']['+'.join(news)]+=1
    return dict(charts=len(base),s_tech_top=old_cnt,candidate_tech_top=new_cnt,**records)


def main(private,out):
    native=['axis_'+s for s in NATIVE]
    root=private/'radarlearn-20261204'
    old=read(private/'tabletransfer/native.tsv',native)
    new=read(root/'multiaxis/predictions.tsv',AXES)
    assert old.keys()==new.keys() and len(old)==6420
    ext=read(root/'data/external/native.tsv',native)
    enf=read(root/'multiaxis/external-predictions.tsv',AXES)
    assert ext.keys()==enf.keys() and len(ext)==768
    write(out,dict(all=compare(old,new),extra=compare(ext,enf),tie_policy='공동 1위에 TECH가 포함된 경우 포함'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();main(a.private,a.out)
