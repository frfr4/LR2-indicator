"""Archive only the additional attack clocks, in small independently verifiable parts."""
from pathlib import Path
import gzip
import hashlib
import subprocess
import sys

import numpy as np
from cohort_l import HERE, Study, select, prior, blind, coverage, timed
from timeline_k import decode, originals, gathered, measure

EVENTS=HERE/"events"


def part(d,i):
    if not d.other[i]:
        return "related"
    if 3<=d.hard[i]<27:
        return "levels"
    # The family-blind set can be replayed after the development run is frozen.
    prefix="final" if d.c.split[i]=="holdout" else "other"
    return prefix+"-"+d.keys[i][0]


def pack(d,exe,root,stage):
    want=select(d)|coverage(d)
    groups={}
    for i in np.flatnonzero(want):
        name=part(d,i)
        if stage in ("all",name.split("-")[0]):
            groups.setdefault(name,[]).append(root/(d.keys[i]+".bms"))
    assert groups
    EVENTS.mkdir(exist_ok=True)
    for name,paths in sorted(groups.items()):
        paths.sort()
        for p in paths:
            if hashlib.md5(p.read_bytes()).hexdigest()!=p.stem:
                raise ValueError(f"unmatched source {p}")
        raw=subprocess.check_output([exe,*paths])
        for p,line in zip(paths,raw.decode().splitlines(),strict=True):
            assert decode(line)[0]==p.stem
        (EVENTS/(name+".tsv.gz")).write_bytes(gzip.compress(raw,mtime=0))
        print(name,len(paths),flush=True)


def extra(d):
    added=select(d)|coverage(d)
    seen=set()
    for f in sorted(EVENTS.glob("*.tsv.gz")):
        with gzip.open(f,"rt") as stream:
            for line in stream:
                md,clocks=decode(line)
                i=d.index[md]
                assert md not in seen and added[i] and f.name==part(d,i)+".tsv.gz"
                seen.add(md)
                yield md,clocks
    assert seen==set(np.array(d.keys)[added])


def clocks(d):
    all_rows=dict(originals(d))
    all_rows.update(gathered(d))
    all_rows.update(extra(d))
    assert set(all_rows)==set(np.array(d.keys)[timed(d)])
    return all_rows


if __name__=="__main__":
    d=Study()
    if len(sys.argv)==4:
        pack(d,Path(sys.argv[1]).resolve(),Path(sys.argv[2]),sys.argv[3])
    else:
        print(len(clocks(d)),"timed",sum(blind(d)&select(d)),"unseen family")
