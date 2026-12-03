"""Separate errors in the winning skill from errors in the absolute scale."""
import csv
import gzip
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
I=HERE.parent/'concurrent'
sys.path.insert(0,str(I))
from contacts import Study, NAMES, write
from baseline import PRIMARY, keyed

OUT=HERE/'results'


def previous(d):
    with gzip.open(I/'results/charts-v53i.tsv.gz','rt') as f:
        lines=f.readlines()
    assert [v.split()[0] for v in lines]==d.keys
    return np.array([v.split()[1:9] for v in lines],float),lines


def retained():
    with gzip.open(I.parent/'research/results/player-chart-check.csv.gz','rt',newline='') as f:
        return {v['md5']:v for v in csv.DictReader(f) if v['lamp']=='hard'}


def main():
    d=Study()
    old=keyed((I/'results/held-scale.tsv').read_text().splitlines()[1:])
    votes=keyed((I/'results/judgments.tsv').read_text().splitlines()[1:])
    actual=retained()
    rows=[]
    for md,v in old.items():
        i=d.index[md]
        code,p,_,_=d.votes.get(i,('-',[],[],None))
        winner=votes[code][8] if code!='-' else ''
        a=actual[md]
        assert int(a['records'])<=d.players[i]
        assert int(a['observed_successes'])<=int(d.stats[i]['observed_at_least_hard'])
        stroke=d.c.motion[i,57]
        rows.append([md,code,v[0],d.hard[i],d.players[i],d.stats[i]['observed_at_least_hard'],'+'.join(p),
                     winner,int(winner in p) if p else '',d.ruler[i],v[3],float(v[5]),stroke,
                     d.c.motion[i,63],d.c.motion[i,69],d.c.motion[i,75],d.stats[i]['total'],
                     d.stats[i]['hard_poor_loss'],a['records'],a['observed_successes'],a['official_expected']])
    assert len(rows)==177
    OUT.mkdir(exist_ok=True)
    write(OUT/'baseline.tsv',['md5','id','set','HARD','players','at_least_hard','primary','I_winner',
         'correct','target','I_peak','error','max_deck_1s','deck_reuse','keyboard_joint','platter_joint',
         'total','hard_poor_loss','other_fold_8plus','hard_8plus','expected_8plus'],sorted(rows,key=lambda row:-abs(row[11])))
    known=[row for row in rows if row[8]!='']
    misses=[row for row in known if abs(row[11])>100]
    print('rated, large deviations, correct winner',len(known),len(misses),sum(row[8] for row in misses))
    for lo,hi in [(3,11),(11,16),(16,26.01)]:
        for busy in (False,True):
            a=np.array([row[11] for row in rows if lo<=row[3]<hi and (row[12]>=6)==busy])
            print(lo,hi,busy,len(a),round(float(np.median(a)),2),sum(a>100),sum(a< -100))


if __name__=='__main__':
    main()
