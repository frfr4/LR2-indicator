"""Report timed hand examples, without using song IDs in the score."""
import gzip
from pathlib import Path
import subprocess
import sys
import numpy as np
from baseline import G, HERE, Study, keyed, write
from timeline import replay
from clock import align


def main(locator,measure):
    d=Study()
    x=replay(d,measure)
    offsets={md:{} for md in d.events}
    with gzip.open(G.parent/"independent/key-clock.tsv.gz","rt") as f:
        for row in f:
            md,j,delta=row.split()
            offsets[md][int(j)]=int(delta)
    text=[]
    for md,data in sorted(d.events.items()):
        seq=align(data,offsets[md])
        text.append(" ".join([md,str(len(seq)),*(f"{t} {k}" for t,k in seq)]))
    raw=subprocess.check_output([Path(locator).resolve()],input="\n".join(text)+"\n",text=True)
    data=keyed(raw.splitlines())
    assert data.keys()==offsets.keys()
    out=[]
    for md,row in data.items():
        i=d.index[md]
        np.testing.assert_allclose(float(row[-1]),x[i,3,88],rtol=0,atol=1.e-7)
        code=d.votes[i][0] if i in d.votes else "-"
        out.append([code,md,d.c.titles[i],*row[:-2],*(round(float(a),5) for a in row[-2:])])
    write(HERE/"results/locations.tsv",["id","md5","title","side_projection","t1_us","t2_us",
          "t3_us","t4_us","lane","restart_us","previous_counts","change","chart_group_load"],sorted(out))
    print(len(out),"charts verified against the original JACK group channel")


if __name__=="__main__":
    main(*sys.argv[1:])
