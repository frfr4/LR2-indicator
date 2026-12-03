"""Quantify finger and chord continuity on the preserved keyboard clock."""
from pathlib import Path
import sys
import gzip

import numpy as np

HERE = Path(__file__).resolve().parent
F = HERE.parent / "independent"
sys.path.insert(0, str(F))
from inputs import Study, write
from clock import align


def counts(rows):
    t, k = np.asarray(rows, np.int64).T
    k = k.astype(int)
    width = np.array([int(x).bit_count() for x in k])
    gap = np.diff(t, prepend=t[0]-1000000)*1e-6
    prev = np.r_[0,k[:-1]]
    recent = gap <= .20
    chord = width>=2
    shared = k & prev
    chord_pair = chord & np.r_[False,chord[:-1]] & recent
    run = np.zeros(7,int)
    longest = 0
    same, varied, rotating, tight = 0,0,0,0
    last = np.full(7,-1000000)
    for i,mask in enumerate(k):
        keys = (mask & (1<<np.arange(7)))>0
        run = keys * (1 + run*recent[i])
        longest = max(longest,run.max())
        tight += ((t[i]-last[keys])<=145000).sum()
        last[keys] = t[i]
        if i<2 or not (recent[i-1] and recent[i]):
            continue
        if k[i]&k[i-1]&k[i-2]:
            same+=1
            if len(set(width[i-2:i+1]))>1:
                varied+=1
        elif chord_pair[i] and shared[i] and shared[i-1]:
            rotating+=1
    # Rates are descriptive only. They are never read by the scorer.
    return [len(k),int(width.sum()),longest,*[round(100.*x/len(k),2) for x in (
        chord.sum(), (chord_pair & (shared!=0)).sum(), same, varied, rotating,
        (recent & (shared==0) & (gap<.075)).sum(), tight)]]


if __name__ == "__main__":
    d = Study()
    offsets = {md:{} for md in d.events}
    with gzip.open(F/"key-clock.tsv.gz","rt") as f:
        for line in f:
            md,i,delta=line.split()
            offsets[md][int(i)] = int(delta)
    rows=[]
    for i in d.reviewed:
        md = d.keys[i]
        code,p,s,_ = d.votes[i]
        rows.append([code,md,"+".join(p),"+".join(s),*counts(align(d.events[md], offsets[md]))])
    write(HERE/"results/continuity.tsv",["id","md5","primary","secondary","rows","keys",
         "longest_run","multi_pct","shared_chord_pct","three_hits_pct","vary_width_pct",
         "rotate_pct","split75_pct","returns145_per100"],rows)
