"""Persist 80 additional attack clocks and only the auxiliary measurements used by N."""
import gzip
from hashlib import md5
from pathlib import Path
import sys
from probe import HERE, targets, before


def pack(extract, folder, raw):
    ids=targets()
    table=before()
    assert len(ids)==80
    clocks={}
    for line in extract.read_bytes().splitlines(keepends=True):
        k=line.split(b"\t",1)[0].decode()
        assert k in ids and k not in clocks
        assert md5((folder/(k+".bms")).read_bytes()).hexdigest()==k
        clocks[k]=line
    assert set(clocks)==ids
    (HERE/"events").mkdir(exist_ok=True)
    for j in range(0,len(ids),20):
        blob=b"".join(clocks[k] for k in sorted(ids)[j:j+20])
        (HERE/f"events/added-{j//20}.tsv.gz").write_bytes(gzip.compress(blob,mtime=0))
    inputs={}
    for path in raw:
        with path.open() as f:
            for line in f:
                k,*v=line.split()
                assert len(v)==46+6*242 and k not in inputs
                if k not in ids:
                    assert [round(float(z),2) for z in v[:8]]==list(map(float,table[k][1:9])),k
                # Eight M axes, raw endurance debt, affected notes and reading decisions.
                inputs[k]=[*(format(float(z),".2f") for z in v[:8]),v[13],v[18],v[25],*v[26:46]]
    assert set(inputs)==ids|{k for k,v in table.items() if v[-1]=="timed"}
    blob="".join("\t".join([k,*inputs[k]])+"\n" for k in sorted(inputs))
    (HERE/"events/observations.tsv.gz").write_bytes(gzip.compress(blob.encode(),mtime=0))
    print(len(ids),"clocks and",len(inputs),"auxiliary rows, M timed ratings matched")


if __name__=="__main__":
    pack(Path(sys.argv[1]),Path(sys.argv[2]),[Path(v) for v in sys.argv[3:]])
