"""Recheck J's extra strong axes from the folded table and preserved onsets."""
import csv
import gzip
import sys
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
J=HERE.parent/"transfer"
OUT=HERE/"results"
sys.path.insert(0,str(J))
from audit_j import Study, NAMES, PRIMARY, keyed, write


def previous(d):
    with gzip.open(J/"results/charts-v53j.tsv.gz","rt") as src:
        lines=src.readlines()
    assert len(lines)==6238 and [row.split()[0] for row in lines]==d.keys
    return np.array([row.split()[1:9] for row in lines],float),lines


def unpack(d):
    with (J/"results/judgments.tsv").open() as f:
        return {d.index[row["md5"]]:np.array([float(row["J_cv_"+a]) for a in NAMES])
                for row in csv.DictReader(f,delimiter="\t")}


def finger(events):
    history=[(-100.,0)]*7
    prior=second=0
    lone=pair=anchored=exchange=separate=chance=0.
    same=length=largest=0
    for us,k,_ in events:
        if not k:
            continue
        now=us/1.e6
        shared=k&prior
        for j in range(7):
            bit=1<<j
            if k&bit:
                t,shape=history[j]
                g=max(.001,now-t)
                effort=.16/((.04+g)*(1+(g/.206)**4))
                if shape:
                    chance+=effort
                    if not bit&shared:
                        separate+=effort
                    elif shared.bit_count()>1:
                        pair+=effort
                    elif min(k.bit_count(),prior.bit_count())==1:
                        lone+=effort
                    elif second&shared:
                        anchored+=effort
                    else:
                        exchange+=effort
                history[j]=now,k
        if k.bit_count()>1 and k==prior:
            length+=1
            same+=1
        else:
            length=1
        largest=max(largest,length)
        second,prior=prior,k
    values=np.array([lone,anchored,exchange,pair,separate])
    np.testing.assert_allclose(values.sum(),chance)
    return [round(chance,2),*np.round(values*100./max(chance,1.e-9),2),same,largest]


def main():
    d=Study()
    j=unpack(d)
    output=[]
    for i in d.reviewed:
        md=d.keys[i]
        code,main,sub,_=d.votes[i]
        role="primary" if "JACK" in main else "secondary" if "JACK" in sub else "unlisted" if main else "uncertain"
        y=j[i]
        output.append([code,md,"+".join(main),"+".join(sub),role,int(y[3]>=.8*max(y)),
            round(y[3]/max(y),4),*finger(d.events[md])])
    OUT.mkdir(exist_ok=True)
    write(OUT/"jack-audit.tsv",["id","md5","primary","secondary","jack_role","strong","jack_ratio",
          "load","lone_pct","anchor_pct","exchange_pct","pair_pct","separated_pct","fixed","longest_same"],output)
    for name in ("primary","secondary","unlisted"):
        a=np.array([v[7:] for v in output if v[4]==name and v[5]],float)
        print(name,len(a),np.round(np.median(a,0),1))
    assert sum(v[4]=="unlisted" and v[5] for v in output)==18


if __name__=="__main__":
    main()
