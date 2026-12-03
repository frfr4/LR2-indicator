"""Replay unbroken 1357/246 passages and matched fingering permutations."""
import numpy as np
import gzip
from pathlib import Path
import subprocess
import sys
from baseline import G, HERE, Study, NAMES, keyed, write
from clock import align


def runs(keys):
    seq=[]
    for t,k in keys:
        if k not in (85,42) or (seq and seq[-1][1]==k):
            if len(seq)>=4:
                yield seq
            seq=[]
        if k in (85,42):
            seq.append((t,k))
    if len(seq)>=4:
        yield seq


def main(exe):
    d=Study()
    delta={md:{} for md in d.events}
    with gzip.open(G.parent/"independent/key-clock.tsv.gz","rt") as f:
        for row in f:
            md,j,us=row.split()
            delta[md][int(j)]=int(us)
    text=[]
    params={}
    for md,events in sorted(d.events.items()):
        i=d.index[md]
        for j,seq in enumerate(runs(align(events,delta[md]))):
            t0=seq[0][0]
            hits=sum(k.bit_count() for _,k in seq)
            code=d.votes[i][0] if i in d.votes else "-"
            # Isolate the keyboard passage and reset the preceding strain.
            # Each permutation preserves row widths and every return interval
            # up to renaming lanes. No platter events are supplied.
            for shape in (85,83,53,51):
                rowid=f"{md}_{j}_{shape}"
                notes=[(t-t0,shape if k==85 else shape^127) for t,k in seq]
                assert all(k.bit_count()==new.bit_count() for (_,k),(_,new) in zip(seq,notes))
                label="/".join("".join(str(n+1) for n in range(7) if mask&(1<<n))
                               for mask in (shape,shape^127))
                params[rowid]=[code,md,j,t0,seq[-1][0],len(seq),hits,label]
                text.append(" ".join([rowid,*(["0"]*72),str(len(seq)),
                                      *(f"{t} {k}" for t,k in notes),"0"]))
    raw=subprocess.check_output([Path(exe).resolve()],input="\n".join(text)+"\n",text=True)
    scored=keyed(raw.splitlines())
    assert list(scored)==list(params)
    rows=[v+scored[key][:5] for key,v in params.items()]
    write(HERE/"results/paired-runs.tsv",["id","md5","run","start_us","end_us","rows",
          "hits","shapes",*NAMES[:5]],rows)
    values=np.array([r[8] for r in rows],float).reshape(-1,4)
    print(len(values),"natural passages in",len({r[1] for r in rows}),"charts")
    print("NOTES original versus both remapped",int(sum(values[:,0]>values[:,3])),
          "higher, median change",round(float(np.median(values[:,0]-values[:,3])),2))


if __name__=="__main__":
    main(sys.argv[1])
