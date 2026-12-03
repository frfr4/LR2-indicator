"""Measure the effect of adding only the original scratch track."""
import sys
from pathlib import Path
import numpy as np

from inputs import HERE, NAMES, Study, keyed, write


def compare(before, after):
    d = Study()
    output = []
    tables = [keyed(Path(path).read_text().splitlines()) for path in (before,after)]
    assert all(rows.keys()==d.events.keys() for rows in tables)
    for md in sorted(d.events):
        row = [md,d.c.titles[d.index[md]],sum(s for _,_,s in d.events[md])]
        for table in tables:
            original, bare = np.asarray(table[md],float).reshape(2,8)
            assert bare[6]==0
            row.extend(np.round(original[:5]-bare[:5],2))
        output.append(row)
    write(HERE/"results/scratch-pairs.tsv",
          ["md5","title","scratch_heads",*(f"{m}_{a}" for m in ("E","F") for a in NAMES[:5])],output)
    for m,start in (("E",3),("F",8)):
        diff=np.array([row[start:start+5] for row in output])
        print(m, "input pairs",len(diff),"changed",sum((diff!=0).any(1)),
              "decreased",sum((diff<0).any(1)),"max abs",abs(diff).max())
    assert not diff.any()


if __name__=="__main__":
    compare(*sys.argv[1:])
