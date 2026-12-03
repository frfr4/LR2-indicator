"""Replay two clocks: bare keys for fingers, original onsets for the turntable."""
import gzip
from pathlib import Path
import subprocess
import numpy as np
from baseline import HERE, G, Study
from inputs import keyed
from clock import align


def replay(d, exe):
    changes = {md:{} for md in d.events}
    with gzip.open(G.parent/"independent/key-clock.tsv.gz","rt") as f:
        for line in f:
            md,i,delta=line.split()
            assert abs(int(delta))==1
            changes[md][int(i)] = int(delta)
    lines=[]
    for md,m in zip(d.keys,d.c.motion):
        full=d.events.get(md,())
        keys=align(full,changes[md]) if full else []
        row = [md,*m[21:93],len(keys),*(f"{us} {k}" for us,k in keys),
               len(full),*(f"{us} {k} {s}" for us,k,s in full)]
        lines.append("\t".join(map(str,row)))
    raw=subprocess.check_output([Path(exe).resolve()],input="\n".join(lines)+"\n",text=True)
    data=keyed(raw.splitlines())
    assert list(data)==d.keys
    return np.asarray(list(data.values()),float).reshape(len(lines),6,-1)


if __name__=="__main__":
    import sys
    d=Study()
    a=replay(d,sys.argv[1])
    np.save(sys.argv[2],a)
    if len(sys.argv)>3:
        from inputs import write
        direct=keyed(Path(sys.argv[3]).read_text().splitlines())
        assert direct.keys()==d.events.keys()
        table=[]
        for md in sorted(direct):
            i=d.index[md]
            x=np.array(direct[md],float).reshape(6,160)
            np.testing.assert_allclose(a[i],x,rtol=0,atol=1.e-7,err_msg=md)
            contacts=[k for _,k,s in d.events[md] if s]
            table.append([d.votes[i][0] if i in d.votes else "-",md,len(contacts),
                          contacts.count(0),sum(bool(k) for k in contacts),
                          *np.round(x[5,83:120:5],4)])
        write(HERE/"results/deck.tsv",["id","md5","scratch","separate","with_keys",
              "independent","repeated","gap_change","after_keys","switch_grip",
              "change_with_keys","outer","return"],table)
