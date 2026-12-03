"""Apply the same compiled attribution to all archived charts and audit the eight outputs."""
import argparse
import csv
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from train import EXAMPLES, REGRESSIONS, HERE
sys.path.insert(0, str(HERE.parent/"research"))
from cohort import AXES, PRIMARY, Cohort, keyed
sys.path.insert(0, str(HERE.parent/"risk"))
from input_tables import write_rows

FIVE=(0,2,3,4,6)


def read(path):
    with gzip.open(path,"rt") as f:
        return list(csv.DictReader(f,delimiter="\t"))


def pattern(row,axes=FIVE):
    peak=max(row[i] for i in axes)
    return "+".join(AXES[i] for i in axes if row[i]>0 and row[i]>=.8*peak)


def hits(scores, index, mask):
    group=scores[mask]
    mine=group[:,index]
    primary=group[:,PRIMARY]
    return [int(np.sum((mine>0)&(mine>=primary.max(1)))),
            int(np.sum((mine>0)&(mine>=np.sort(primary,axis=1)[:,-2]))),
            int(np.sum((mine>0)&(mine>=.8*primary.max(1))))]


def run(executable,out,direct=None,game=None):
    out.mkdir(parents=True,exist_ok=True)
    c=Cohort()
    rows=read(HERE.parent/"compound/results/charts.tsv.gz")
    assert [r["md5"] for r in rows]==c.keys
    old=np.array([[float(r[axis]) for axis in AXES] for r in rows])
    with tempfile.TemporaryFile(mode="w+") as f:
        for md,prior,motion in zip(c.keys,old,c.motion):
            f.write(md+"\t"+"\t".join(map(str,[*prior,*motion]))+"\n")
        f.seek(0)
        native=keyed(subprocess.check_output([str(executable.resolve())],stdin=f,text=True).splitlines())
    assert list(native)==c.keys
    new=np.array([native[k] for k in c.keys],float)
    assert new.shape==(6238,8) and np.isfinite(new).all() and (new>=0).all()
    assert np.array_equal(old[:,[5,7]],new[:,[5,7]]) and np.array_equal(old[:,PRIMARY].max(1),new[:,PRIMARY].max(1))
    assert np.array_equal(old.max(1),new.max(1))
    if direct:
        measured=keyed(direct.read_text().splitlines())
        assert set(EXAMPLES)<=measured.keys()
        for k,v in measured.items():
            np.testing.assert_allclose(np.array(v,float),np.array(native[k],float),atol=.011,rtol=0,err_msg=k)
    else:
        measured={}
    with gzip.open(HERE.parent/"risk/results/charts-v53.tsv.gz","rt") as f:
        previous=keyed(f.read().splitlines())
    merged = "".join("\t".join([k,*native[k],*previous[k][8:]])+"\n" for k in c.keys).encode()
    (out/"charts-v53d.tsv.gz").write_bytes(gzip.compress(merged,mtime=0))
    if game:
        played=keyed(game.read_text().splitlines())
        if set(played)!=set(measured):raise ValueError("game and direct inputs differ")
        for md,r in played.items():
            if r[:8]!=native[md]:raise ValueError("catalog diverges from actual game "+md)
            np.testing.assert_allclose(np.array(r[8:10],float),np.array([previous[md][12],previous[md][11]],float),atol=.005,rtol=0)
    else:
        played={}
    level=np.array([float(r["official_hard"]) if r["official_hard"] else np.nan for r in rows])
    pop=np.array([int(r["players"]) for r in rows])
    primary=np.array(PRIMARY)
    def winners(scores):
        return [AXES[i] for i in primary[np.argmax(scores[:,PRIMARY],axis=1)]]
    before,after=winners(old),winners(new)
    # Preserve which families were never used to fit the two probabilities.
    seen=~np.isin(c.family,c.family[[c.keys.index(md) for md in (*EXAMPLES,*REGRESSIONS)]])
    memberships=[set(r["community_mentions"].split(","))-{""} for r in rows]
    comparison=[]
    for label,subset in (("all",np.ones(len(old),bool)),("development",seen&(c.split=="development")),
                         ("holdout",c.split=="holdout"),("reserved",c.split=="reserved"),
                         ("named_families",~seen),("1000players_HARD_3_to_26", (pop>=1000)&(level>=3)&(level<=26))):
        for source,tags in (("specialist",c.labels),("community_mentions",memberships)):
            for j in FIVE:
                valid=subset & np.array([AXES[j] in labels for labels in tags])
                comparison.append([label,source,AXES[j],int(valid.sum()),*hits(old,j,valid),*hits(new,j,valid)])
    write_rows(out/"pattern-checks.tsv",["population","source","axis","positive","C_first","C_top2","C_80pct","candidate_first","candidate_top2","candidate_80pct"],comparison)
    nums=[]
    for band in range(3,27):
        for label,condition in (("all",np.ones(len(old),bool)),("1000players",pop>=1000)):
            take=(level>=band)&(level<band+1)&condition
            for j,axis in enumerate(AXES):
                def quant(a):
                    return np.round(np.quantile(a[take,j],[.25,.5,.75]),2) if take.any() else [""]*3
                nums.append([band,label,axis,int(take.sum()),*quant(old),*quant(new)])
    write_rows(out/"hard-bands.tsv",["hard_floor","population","axis","n","C_q25","C_median","C_q75","candidate_q25","candidate_median","candidate_q75"],nums)
    write_rows(out/"charts.tsv.gz",["md5","title","split","players","hard","C_first","candidate_first","C_five","candidate_five",
                 *["C_"+n for n in AXES],*AXES],
               ([k,r["title"],s,r["players"],r["official_hard"],b,a,pattern(o),pattern(n),*o,*n]
                for k,r,s,b,a,o,n in zip(c.keys,rows,c.split,before,after,old,new)))
    mina=read(out/"mina-reference.tsv.gz")
    lookup={k:i for i,k in enumerate(c.keys)}
    agreements=[]
    for layout in ("seven","four_max"):
        for popname in ("all","outside_training_families"):
            for target in ("NOTES","DELAY"):
                for margin in (0.,1.):
                    indices=[]
                    for item in mina:
                        i=lookup.get(item["md5"])
                        if i is None or (popname!="all" and c.split[i]=="development" and seen[i]):continue
                        note=max(float(item[layout+"_jumpstream"]),float(item[layout+"_handstream"]))
                        delay=float(item[layout+"_stream"])
                        if (note-delay if target=="NOTES" else delay-note)>margin:indices.append(i)
                    j,k=(0,2) if target=="NOTES" else (2,0)
                    agreements.append([layout,popname,target,margin,len(indices),int(sum(old[indices,j]>old[indices,k])),int(sum(new[indices,j]>new[indices,k]))])
    write_rows(out/"mina-agreement.tsv",["layout","population","higher_skill","margin_msd","n","C_pair_agrees","candidate_pair_agrees"],agreements)
    compound={}
    for kind,values in (("C",old),("candidate",new)):
        group=Counter()
        for a,labels in zip(values,c.labels):
            if len(labels)==2:
                group["registered_pairs"]+=1
                group["both_80pct"]+=labels<=set(pattern(a,PRIMARY).split("+"))
                group["both_top2"]+=labels<=set(AXES[i] for i in primary[np.argsort(-a[primary],kind="stable")[:2]])
        compound[kind]={"specialist_pairs":dict(group),"all_five_strong_axis_counts":dict(Counter(len(pattern(a).split("+")) if pattern(a) else 0 for a in values))}
    report={"records":len(new),"fields":len(AXES),"direct_matches":len(measured),"mina_archived":len(mina),
            "mina_in_catalog":sum(row["md5"] in lookup for row in mina),"primary_winners":{"C":dict(Counter(before)),"candidate":dict(Counter(after))},
            "changed_by_axis":dict(zip(AXES,(old!=new).sum(0).tolist())),"compound":compound}
    report.update(game_cold_and_warm=len(played),catalog_sha256=hashlib.sha256(merged).hexdigest())
    (out/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("executable",type=Path);p.add_argument("--direct",type=Path)
    p.add_argument("--game",type=Path)
    p.add_argument("--out",type=Path,default=HERE/"results")
    a=p.parse_args();run(a.executable,a.out,a.direct,a.game)
