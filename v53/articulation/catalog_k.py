"""Keep metadata, the two non-pattern axes, order and every provisional row."""
import gzip
import hashlib
from pathlib import Path
import numpy as np
from audit_k import OUT, PRIMARY, previous
from timeline_k import timed


def catalog(d,scores):
    before,lines=previous(d)
    t=timed(d)
    np.testing.assert_array_equal(scores[~t],before[~t])
    np.testing.assert_array_equal(scores[:,[5,7]],before[:,[5,7]])
    rows=[]
    for i,line in enumerate(lines):
        cells=line.split()
        assert cells[0]==d.keys[i] and cells[-1]==("timed" if d.timed[i] else "summary")
        if t[i]:
            for a in PRIMARY:
                cells[1+a]=f"{scores[i,a]:.2f}"
            cells[-1]="timed"
            line="\t".join(cells)+"\n"
        rows.append(line)
    blob="".join(rows).encode()
    (OUT/"charts-v53k.tsv.gz").write_bytes(gzip.compress(blob,mtime=0))
    return hashlib.sha256(blob).hexdigest()
