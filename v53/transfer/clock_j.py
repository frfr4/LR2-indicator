"""Replay two clocks: bare keys for fingers, original onsets for the turntable."""
import gzip
from pathlib import Path
import subprocess
import numpy as np
from audit_j import Study
from baseline import G
from inputs import keyed
from clock import align


def replay(d, exe, *args):
    changes = {md:{} for md in d.events}
    with gzip.open(G.parent/"independent/key-clock.tsv.gz","rt") as f:
        for line in f:
            md,i,delta=line.split()
            assert abs(int(delta))==1
            changes[md][int(i)] = int(delta)
    lines=[]
    for md,m,stats in zip(d.keys,d.c.motion,d.stats):
        full=d.events.get(md,())
        keys=align(full,changes[md]) if full else []
        row = [md,stats["total"],*m[21:93],len(keys),*(f"{us} {k}" for us,k in keys),
               len(full),*(f"{us} {k} {s}" for us,k,s in full)]
        lines.append("\t".join(map(str,row)))
    raw=subprocess.check_output([Path(exe).resolve(),*args],input="\n".join(lines)+"\n",text=True)
    data=keyed(raw.splitlines())
    assert list(data)==d.keys
    return np.asarray(list(data.values()),float).reshape(len(lines),6,-1)
