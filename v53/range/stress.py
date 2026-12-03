"""Compare the same 2,755 charts at normal, mirrored, 98% and 102% speed."""
import csv
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OUT = HERE/"results"
AXES = ("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")


def rows(path,n):
    result = {}
    with (gzip.open(path,"rt") if Path(path).suffix==".gz" else Path(path).open()) as src:
        for line in src:
            md,*fields=line.split()
            assert md not in result and len(fields)==n
            result[md]=tuple(map(float,fields))
            assert all(math.isfinite(v) and v>=0 for v in result[md])
    assert len(result)==2755
    return result


def measure(pairs,prior,current):
    with gzip.open(OUT/"charts-v53m.tsv.gz","rt") as src:
        table={r[0]:tuple(map(float,r[1:9])) for r in map(str.split,src) if r[-1]=="timed"}
    with (OUT/"changes.tsv").open() as f:
        changes={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    with (HERE/"screens.tsv").open() as f:
        reports={r["md5"] for r in csv.DictReader(f,delimiter="\t")}
    assert pairs.keys()==prior.keys()==current.keys()==table.keys()
    removed=0
    for md,v in table.items():
        original,bare=pairs[md][:8],pairs[md][8:]
        assert original==v and v[:5]==bare[:5] and bare[6]==0.,md
        removed+=v[6]>0.
        predicted=v[:5]+v[6:7]
        base=tuple(float(changes[md]["L2_"+a]) for a in AXES) if md in changes else predicted
        assert prior[md][:6]==base and current[md][:6]==predicted,md
        assert all(x<=y for x,y in zip(prior[md],current[md])),md
    out={"rows":len(table),"nonzero_scratch_removed":removed}
    with (OUT/"screen-speed.tsv").open("w") as f:
        print("md5","version","speed","winner","peak",*AXES,sep="\t",file=f)
        for md in sorted(reports):
            for tag,source in (("L2",prior),("M",current)):
                for scale,start in ((98,12),(100,0),(102,18)):
                    scores=source[md][start:start+6]
                    print(md,tag,scale,AXES[scores.index(max(scores))],max(scores),*scores,sep="\t",file=f)
    with (OUT/"reversals.tsv").open("w") as f:
        print("version","md5","axis98","peak98","axis100","peak100","axis102","peak102","worst_drop",sep="\t",file=f)
        for tag,values in (("L2",prior),("M",current)):
            for group,sample in (("all",table),("screens",reports)):
                total=flips=mirror=down=over10=0
                worst=0.
                for md in sorted(sample):
                    v=values[md]
                    mirror+=v[:6]!=v[6:12]
                    triplet=(v[12:18],v[:6],v[18:24])
                    peaks=[max(z) for z in triplet]
                    labels=[AXES[z.index(max(z))] for z in triplet]
                    flips+=len(set(labels))!=1
                    drop=round(max(peaks[0]-peaks[1],peaks[1]-peaks[2],0.),2)
                    down+=drop>0.
                    over10+=drop>10.
                    worst=max(worst,drop)
                    total+=1
                    if drop>0. and group=="all":
                        print(tag,md,*(x for t in zip(labels,peaks) for x in t),drop,sep="\t",file=f)
                assert mirror==0
                out[tag+"_"+group]=dict(n=total,mirror_changes=mirror,winner_changes=flips,
                                         peak_drops=down,over10=over10,largest_drop=worst)
    (OUT/"stress.json").write_text(json.dumps(out,indent=2)+"\n")
    print(out)


if __name__=="__main__":
    files=[OUT/(s+".tsv.gz") for s in ("bare-keys","speed-l2","speed-m")]
    inputs=sys.argv[1:] or files
    assert len(inputs)==3
    measure(*(rows(path,n) for path,n in zip(inputs,(16,24,24))))
    if sys.argv[1:]:
        for path,dest in zip(inputs,files):
            dest.write_bytes(gzip.compress(Path(path).read_bytes(),mtime=0))
