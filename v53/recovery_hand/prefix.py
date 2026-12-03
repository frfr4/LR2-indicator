"""Trace rises on reviewed examples. Scores refer to all keyboard rows through t."""
import csv
import gzip
from pathlib import Path
import subprocess
import sys
import numpy as np
from baseline import G, HERE, NAMES, Study
from clock import align


def main(exe):
    d=Study()
    delta={md:{} for md in d.events}
    with gzip.open(G.parent/"independent/key-clock.tsv.gz","rt") as f:
        for row in f:
            md,j,us=row.split()
            delta[md][int(j)]=int(us)
    out=HERE/"results"
    traces=[]
    cases={"13-10","17-14","09-07","25-12","26-15","23-10"}
    with (out/"judgments.tsv").open() as f:
        for v in csv.DictReader(f,delimiter="\t"):
            if v["id"] not in cases:
                continue
            md=v["md5"]
            seq=align(d.events[md],delta[md])
            request=" ".join([v["id"],str(len(seq)),*(f"{t} {k}" for t,k in seq)])
            raw=subprocess.check_output([Path(exe).resolve()],input=request+"\n",text=True)
            lines=raw.splitlines()
            assert len(lines)==len(seq)
            before=np.zeros(5)
            for j,row in enumerate(lines):
                code,i,t,mask,*values=row.split()
                assert (code,int(i),int(t),int(mask))==(v["id"],j,*seq[j])
                keys="".join(str(b+1) for b in range(7) if int(mask)&(1<<b))
                current=np.asarray(values,float)
                traces.append([code,i,t,keys,*values,*np.round(current-before,2)])
                before=current
            np.testing.assert_array_equal(before,np.asarray([v[a] for a in NAMES[:5]],float))
            print(code,len(lines),"prefix scores verified",flush=True)
    assert set(r[0] for r in traces)==cases
    h=["id","row","t_us","keys",*NAMES[:5],*("delta_"+a for a in NAMES[:5])]
    raw="".join("\t".join(map(str,r))+"\n" for r in [h,*traces])
    (out/"prefix.tsv.gz").write_bytes(gzip.compress(raw.encode(),mtime=0))


if __name__=="__main__":
    main(sys.argv[1])
