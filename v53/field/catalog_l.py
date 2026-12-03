"""Preserve K.1 metadata and provisional rows byte for byte."""
import gzip
import hashlib
from pathlib import Path
import sys

import numpy as np
from cohort_l import K, OUT, Study, PRIMARY, timed


def catalog(d,ids,x):
    with gzip.open(K/"results/charts-v53k.tsv.gz","rt") as f:
        rows=f.readlines()
    assert [r.split()[0] for r in rows]==d.keys
    np.testing.assert_array_equal(ids,np.flatnonzero(timed(d)))
    previous=np.array([r.split()[1:9] for r in rows],float)
    ref=previous.copy()
    ref[np.ix_(ids,PRIMARY)]=x[:,:,0]
    current=previous.copy()
    current[np.ix_(ids,PRIMARY)]=x[:,:,3]
    for i in ids:
        cells=rows[i].split()
        for a in PRIMARY:
            cells[1+a]=f"{current[i,a]:.2f}"
        cells[-1]="timed"
        rows[i]="\t".join(cells)+"\n"
    blob="".join(rows).encode()
    OUT.mkdir(exist_ok=True)
    (OUT/"charts-v53l.tsv.gz").write_bytes(gzip.compress(blob,mtime=0))
    return ref,current,hashlib.sha256(blob).hexdigest()


if __name__=="__main__":
    data=np.load(sys.argv[1])
    print(catalog(Study(),data["ids"],data["x"])[2])
