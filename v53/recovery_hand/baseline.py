"""Inspect v53G before changing the way we measure a player's hands."""
from pathlib import Path
import gzip
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
G = HERE.parent / "gesture"
sys.path.insert(0,str(G))
from inspect_motion import Study
from inputs import PRIMARY, NAMES, keyed, write


def previous(d):
    with gzip.open(G/"results/charts-v53g.tsv.gz", "rt") as f:
        data = keyed(f.read().splitlines())
    assert list(data)==d.keys
    return np.array([data[k][:8] for k in d.keys], float)


def inspect(d):
    scores=previous(d)
    labels=[*NAMES[:5],"STAMINA","SCRATCH","SOF-LAN"]
    records=[]
    for i in np.flatnonzero(d.high & d.timed):
        score=scores[i]
        m=d.c.motion[i,21:93].reshape(12,6)
        records.append([d.votes[i][0] if i in d.votes else "-", d.keys[i],
                        d.players[i],d.hard[i],d.ruler[i],labels[score.argmax()],
                        score.max(),round(score.max()-d.ruler[i],3),
                        *np.round(m[[0,1,2,3,6]][:,:3].ravel(),3)])
    records.sort(key=lambda row:row[7])
    assert len(records)==186 and sum(abs(row[7])>100 for row in records)==60
    write(HERE/"results/baseline.tsv",["id","md5","players","HARD","ruler","peak_axis","G","delta",
          *(f"{name}_{sec}" for name in ["keys","busy_hand","retap","grip","deck"] for sec in (1,4,12))],records)
    for lower,upper in [(3,6),(6,11),(11,16),(16,21),(21,24),(24,26.01)]:
        rows=np.array([row[7] for row in records if lower<=row[3]<upper])
        print(lower,len(rows),np.round(np.median(rows),2),sum(rows>100),sum(rows< -100))


if __name__=="__main__":
    inspect(Study())
