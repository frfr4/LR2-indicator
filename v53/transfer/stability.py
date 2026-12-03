"""Audit held-family margins, plausible extra axes, physical contrasts and risk."""
import csv
import gzip
import json
from pathlib import Path
import sys
import numpy as np
from audit_j import HERE, I, OUT, NAMES, PRIMARY, Study, keyed, write


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f,delimiter="\t"))


def rated(d,table):
    by_code=read(OUT/"judgments.tsv")
    output=[]
    counts={}
    for name in ("I_group_cv","J_group_cv","I","J"):
        margins=[]
        for row in by_code:
            if not row["primary"]:
                continue
            primary=set(row["primary"].split("+"))
            secondary=set(row["secondary"].split("+"))-{""}
            strong=set(row[name+"_strong"].split("+"))
            included=primary<=strong
            extra=strong-primary-secondary
            if name in ("I_group_cv","J_group_cv"):
                v=np.array([float(row[name[0]+"_cv_"+a]) for a in NAMES])
            else:
                i=d.index[row["md5"]]
                v=table[name][i,PRIMARY]
            order=np.argsort(-v)
            lead=v[order[0]]-v[order[1]]
            margin=max(t for a,t in zip(NAMES,v) if a in primary)-max(t for a,t in zip(NAMES,v) if a not in primary)
            margins.append([included,not extra,included and not extra,lead<=10.,abs(margin)<=10.])
            output.append([row["id"],row["md5"],name,row["primary"],row["secondary"],
                    NAMES[order[0]],NAMES[order[1]],round(lead,2),round(margin,2),
                    "+".join(sorted(primary-strong)), "+".join(sorted(extra)),len(extra)])
        assert len(margins)==97
        counts[name]=dict(zip(("all_primary_strong","no_unlisted","both","lead_le10","border_le10"),
                              map(int,np.sum(margins,axis=0))))
    write(OUT/"margins.tsv",["id","md5","model","primary","secondary","winner","second","lead",
          "best_primary_minus_best_other","weak_primary","unlisted_strong","n_unlisted"],output)
    return counts


def scale():
    rows=read(OUT/"errors.tsv")
    output=[]
    for grade in range(3,27):
        sub=[v for v in rows if int(float(v["HARD"]))==grade]
        for key in ("I","J"):
            a=np.array([float(v[key+"_error"]) for v in sub])
            output.append([grade,key,len(a),
                         *(np.round([np.median(a),np.median(abs(a)),np.mean(abs(a))],2) if len(a) else [""]*3),
                         int(sum(a>100)),int(sum(a< -100))])
    write(OUT/"held-bands.tsv",["HARD","model","n","bias_median","absolute_median","absolute_mean",
          "above100","below100"],output)
    a,b=(np.array([abs(float(v[k+"_error"])) for v in rows]) for k in ("I","J"))
    return {"closer":int(sum(b<a)),"farther":int(sum(b>a)),"equal":int(sum(b==a)),
            "returned":int(sum((a>100)&(b<=100))),"new":int(sum((a<=100)&(b>100)))}


def paired(d,table):
    sample=I.parent/"risk/results/matched-players.tsv.gz"
    with gzip.open(sample,"rt") as f:
        pairs=[row for row in csv.DictReader(f,delimiter="\t") if row["lamp"]=="hard" and
            row["population"]=="1000_players_each" and float(row["cost_factor"])==1.5]
    rows=[]
    for row in pairs:
        i,j=(d.index[row[k]] for k in ("costly","comparison"))
        rows.append([d.keys[i],d.keys[j],row["shared_players"],row["costly_only_clear"],
             row["comparison_only_clear"],d.hard[i],d.hard[j],
             *(round(v[i].max()-v[j].max(),2) for v in table.values())])
    write(OUT/"paired-risk.tsv",["costly","comparison","shared","costly_only","comparison_only",
                "costly_HARD","comparison_HARD","I_gap","J_gap"],rows)
    audit={"pairs":len(rows),"counts":np.array([r[2:5] for r in rows],int).sum(0).tolist()}
    ids={d.keys[i] for i in np.flatnonzero(d.high)}
    for key in ("development","other"):
        obs=[s for s in read(OUT/"risk.tsv") if s["md5"] in ids and int(s["development"])==(key=="development")]
        assert len(obs)==8
        part={"n":len(obs)}
        for a in ("I_peak","J_without_risk","J_peak"):
            e=np.array([abs(float(s[a])-float(s["target"])) for s in obs])
            part[a]=[round(float(np.median(e)),2),int(sum(e>100))]
        audit[key]=part
    return audit


def variations(d,table,source):
    direct=keyed(Path(source).read_text().splitlines())
    assert direct.keys()==d.events.keys()
    idx=np.array([d.index[k] for k in direct])
    x=np.array(list(direct.values()),float).reshape(-1,4,6)
    base=x[:,0]
    np.testing.assert_array_equal(base,table["J"][idx][:,PRIMARY])
    np.testing.assert_array_equal(base,x[:,1])
    assert np.isfinite(x).all() and x.min()>=0.
    y=x[:,2:]
    delta=abs(y-base[:,None])
    change=(y.argmax(2)!=base.argmax(1)[:,None])
    peak_drop=y[:,1].max(1)<y[:,0].max(1)
    assert not peak_drop.any()
    write(OUT/"speed-tests.tsv",["md5","id","title","original","slow","fast","max_change","axis",
          *(k+"_"+a for k in ("baseline","slow","fast") for a in NAMES)],
          [[d.keys[i],d.votes.get(i,["-"])[0],d.c.titles[i],
            *(NAMES[k] for k in x[j,[0,2,3]].argmax(1)),round(delta[j].max(),2),
            NAMES[delta[j].max(0).argmax()],*x[j,[0,2,3]].ravel()]
           for j in np.argsort(-delta.max((1,2))) for i in [idx[j]]])
    return dict(n=len(idx),mirror_equal=len(idx),winner_changes=change.sum(0).tolist(),
                any_change=int(change.any(1).sum()),faster_lower=int(peak_drop.sum()),
                largest_per_axis=np.round(delta.max((0,1)),2).tolist())


if __name__=="__main__":
    d=Study()
    table={}
    for name,src in [("I",I/"results"),("J",OUT)]:
        with gzip.open(src/f"charts-v53{name.lower()}.tsv.gz","rt") as f:
            lines=[v.split() for v in f]
        assert [v[0] for v in lines]==d.keys
        table[name]=np.array([v[1:9] for v in lines],float)
    report=dict(roles=rated(d,table),error=scale(),risk=paired(d,table))
    if len(sys.argv)>1:
        report["speed"]=variations(d,table,sys.argv[1])
    else:
        # Recheck the preserved observations even without the original BMS.
        data=read(OUT/"speed-tests.tsv")
        assert {v["md5"] for v in data}==set(d.events)
        for row in data:
            np.testing.assert_array_equal(table["J"][d.index[row["md5"]],PRIMARY],
                           [float(row["baseline_"+a]) for a in NAMES])
        print("Timing stress requires the MD5-verified originals. Checked stored baselines only.")
    print(report)
    if "speed" in report:
        (OUT/"diagnostics.json").write_text(json.dumps(report,indent=2)+"\n")
