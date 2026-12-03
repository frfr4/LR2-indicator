"""Produce the catalog and compare L.2 and M on exactly the same clocks."""
import csv
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

from calibration_m import HERE, OUT, Study, PRIMARY, NAMES, load, extra, original, header, write
from cache_m import cache_table
from report_unit import compare
from report_k import roles
from cohort_l import select, blind, panels


def report(d,ids,x):
    rows=original(d)
    added=extra(d,rows)
    timed=np.array([r[-1]=="timed" for r in rows])
    assert set(ids)==set(np.flatnonzero(timed))|{d.index[k] for k in added}
    assert x.shape==(2755,6,9) and len(added)==128
    assert np.isfinite(x).all() and (x>=0.).all()
    assert header(d,ids,x)==(HERE/"anchors_m.hpp").read_text()
    before=np.array([r[1:9] for r in rows],float)
    np.testing.assert_array_equal(before[timed][:,PRIMARY],x[timed[ids],:,0])
    before[np.ix_(ids,PRIMARY)]=x[:,:,0]
    after=before.copy()
    after[np.ix_(ids,PRIMARY)]=x[:,:,1]
    assert (after>=before).all()
    for i in ids:
        for a in PRIMARY:
            rows[i][1+a]=f"{after[i,a]:.2f}"
        rows[i][-1]="timed"
    blob="".join("\t".join(r)+"\n" for r in rows).encode()
    digest=hashlib.sha256(blob).hexdigest()
    (OUT/"charts-v53m.tsv.gz").write_bytes(gzip.compress(blob,mtime=0))
    compare(d,{"L2":before,"M":after},OUT)
    l,m=before[:,PRIMARY],after[:,PRIMARY]
    solo=(d.tags.sum(1)==1)&~panels(d)[0]&blind(d)&select(d)
    assert solo.sum()==363
    with (HERE/"screens.tsv").open() as f:
        screens=list(csv.DictReader(f,delimiter="\t"))
    focus=np.array([d.index[r["md5"]] for r in screens])
    for i,row in zip(focus,screens):
        np.testing.assert_array_equal(before[i],np.array(list(row.values())[1:9],float))
        assert float(rows[i][12])==float(row["HARD"])
    def cases(indices):
        for i in indices:
            yield [d.keys[i],d.c.titles[i],d.stats[i]["oj"],int(d.players[i]),d.stats[i]["walkure_hard"],
                   NAMES[l[i].argmax()],l[i].max(),NAMES[m[i].argmax()],m[i].max(),
                   *l[i],*m[i],before[i,5],before[i,7]]
    cols=["md5","title","oj","players","walkure_hard","L2_axis","L2_max","M_axis","M_max",
          *("L2_"+a for a in NAMES),*("M_"+a for a in NAMES),"STAMINA","SOF-LAN"]
    write(OUT/"screens.tsv",cols,list(cases(focus)))
    oj=np.array([int(r["oj"] or -1) for r in d.stats])
    write(OUT/"upper.tsv",cols,list(cases([i for i in ids if oj[i]>=5 or d.keys[i] in added])))
    different=(m!=l).any(1)
    write(OUT/"changes.tsv",cols,list(cases(np.flatnonzero(different))))
    group=[]
    for g in range(5,9):
        mask=oj==g
        assert np.isin(np.flatnonzero(mask),ids).all()
        for tag,values in (("L2",l),("M",m)):
            peaks=values[mask].max(1)
            group.append([g,tag,int(mask.sum()),*np.round(np.quantile(peaks,[0,.25,.5,.75,1]),2),
                          int((peaks>=1000).sum())])
    write(OUT/"oj.tsv",["oj","version","charts","min","q25","median","q75","max","at_least_1000"],group)
    summary=dict(catalog_sha256=digest,cache=cache_table(),rows=len(rows),timed=len(ids),new=len(added),
                 changed=int(different.sum()),changed_winner=int((l.argmax(1)!=m.argmax(1)).sum()),
                 changed_support=int(sum(different&d.high)),wins={},review={})
    for tag,z in (("L2",l),("M",m)):
        summary["wins"][tag]=int(sum(z[solo].argmax(1)==d.tags[solo].argmax(1)))
        summary["review"][tag]=roles(d,z)
    (OUT/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
    print({k:v for k,v in summary.items() if k!="review"})
    for label,v in summary["review"].items():print(label,v["winner"],v["covered"],v["exact_all"])


if __name__=="__main__":
    data=Study()
    if sys.argv[1]=="--verify-archive":
        import tempfile
        with np.load(sys.argv[2],allow_pickle=False) as saved, tempfile.TemporaryDirectory() as tmp:
            original_dir=OUT
            OUT=Path(tmp)
            report(data,saved["ids"],saved["x"])
            for candidate in OUT.iterdir():
                expected=original_dir/candidate.name
                if candidate.suffix==".gz":
                    assert gzip.decompress(candidate.read_bytes())==gzip.decompress(expected.read_bytes()),candidate.name
                else:
                    assert candidate.read_text()==expected.read_text(),candidate.name
            print("The archived timings reproduce the catalog and all comparison reports")
    else:
        report(data,*load(data,Path(sys.argv[1])))
