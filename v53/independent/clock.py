"""Sparse rounding corrections relative to the first keyboard onset."""
import gzip
from pathlib import Path
import sys
from inputs import Data, HERE, keyed

def align(events, delta):
    rows = [(t,m) for t,m,_ in events if m]
    return [(t-rows[0][0]+delta.get(i,0),m) for i,(t,m) in enumerate(rows)]

if __name__=="__main__":
    d = Data()
    times = keyed(Path(sys.argv[1]).read_text().splitlines())
    assert times.keys() == d.events.keys()
    output = []
    for k in sorted(times):
        points = align(d.events[k],{})
        assert len(points)==len(times[k])
        for i,((us,mask),original) in enumerate(zip(points,times[k])):
            t,m = map(int,original.split())
            assert mask == m and abs(t-us)<=1
            if t!=us:
                output.append(f"{k}\t{i}\t{t-us}\n")
    print(len(output),"one-microsecond corrections")
    (HERE/"key-clock.tsv.gz").write_bytes(gzip.compress("".join(output).encode(),mtime=0))
