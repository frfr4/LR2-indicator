"""고정 후보 평가 뒤 TOTAL로 뒤집힌 순서를 다른 곡군의 공통 BEST와 대조한다."""
import argparse
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'rounds'))
import common
from players_fit import joined
from study import QUESTIONS, coordinates


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('replay',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    common.OUT=args.output.resolve()
    common.OUT.mkdir(parents=True,exist_ok=True)
    d=common.load()
    _,loads=coordinates(d,args.replay)
    selected=np.flatnonzero(~d['dev'] & np.isfinite(d['Y'][:,0]))
    pred=loads.mean((1,2))[selected]
    current=common.read_table(common.S/'results/charts-v53s.tsv.gz')[d['T']]
    assert np.array_equal(current[:,0],d['md'])
    hard=current[selected,12].astype(float)
    ref=d['Y'][selected,0]
    omitted=np.isin(d['family'][selected],d['family'][np.isin(d['md'],QUESTIONS)])
    u,i,v=joined(d)
    index=np.full(len(d['md']),-1)
    index[selected]=np.arange(len(selected))
    keep=index[i]>=0
    grid=np.zeros((len(selected),int(u.max())+1),np.uint8)
    grid[index[i[keep]],u[keep]]=v[keep]
    played=(grid>0).astype('f')
    passed=(grid>=2).astype('f')
    common_n=played@played.T
    exclusive=passed@(played-passed).T
    a,b=np.triu_indices(len(selected),1)
    best=exclusive[a,b]-exclusive[b,a]
    viable=(d['family'][selected[a]]!=d['family'][selected[b]])
    viable&=(common_n[a,b]>=100)&(exclusive[a,b]+exclusive[b,a]>=10)&(best!=0)
    viable&=np.isfinite(pred[a,2])&np.isfinite(pred[b,2])
    diff=pred[b]-pred[a]
    reverse=(diff[:,1]*diff[:,2]<0)
    rows=[]
    for name,profile in [('all',viable),('near_S_HARD',viable&(abs(hard[a]-hard[b])<=1))]:
        for kind,eligible in [('all_families',profile),('omit_requested_families',profile&~omitted[a]&~omitted[b])]:
            for target,sign in [('public_EASY',ref[b]-ref[a]),('BEST',best)]:
                mask=eligible&(sign!=0)
                for mode,take in [('all_pairs',mask),('reversed_pairs',mask&reverse)]:
                    counts=(sign[take,None]*diff[take]>0).sum(axis=0)
                    charts=np.unique(np.r_[selected[a[take]],selected[b[take]]])
                    rows.append([name,kind,target,mode,take.sum(),len(charts),len(np.unique(d['family'][charts])),
                                 *counts.tolist()])
    common.save('recovery_pairs.tsv',['comparison','families','target','subset','pairs','charts','family_count',
                                     'uniform_agree','chronological_agree','actual_TOTAL_agree'],rows)


if __name__=='__main__':
    main()
