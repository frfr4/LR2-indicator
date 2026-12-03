"""Apply the single display function, leaving every provisional row unchanged."""
import gzip
import hashlib
import sys

import numpy as np
from ruler_l import load, ROOT, OUT, Study, header, learn, transform, PRIMARY, timed


def create(d,display=transform,out=OUT,version="v53l1"):
    rows,y=load(d)
    model=learn(d)
    assert header(model)==(ROOT/"offset.hpp").read_text()
    t=timed(d)
    result=y.copy()
    sel=np.ix_(t,PRIMARY)
    model=(model[0],np.round(model[1],12))
    result[sel]=display(y[sel],model).round(2)
    np.testing.assert_array_equal(result[sel].argmax(1),y[sel].argmax(1))
    for i in np.flatnonzero(t):
        line=rows[i].split()
        for a in PRIMARY:
            line[1+a]=f"{result[i,a]:.2f}"
        rows[i]="\t".join(line)+"\n"
    raw="".join(rows).encode()
    out.mkdir(exist_ok=True)
    (out/f"charts-{version}.tsv.gz").write_bytes(gzip.compress(raw,mtime=0))
    return result,hashlib.sha256(raw).hexdigest()


if __name__=="__main__":
    print(create(Study())[1])
