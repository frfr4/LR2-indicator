"""Fix the evaluation population before inspecting new native scores."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
K=HERE.parent/"articulation"
sys.path.insert(0,str(K))
from audit_k import Study, NAMES, PRIMARY, write
from timeline_k import timed as prior

URL="https://akaza2nd.github.io/zetsu/"
ARM=HERE/"arm.tsv"
OUT=HERE/"results"


def import_arm(d,source):
    data=source.read_bytes()
    members={r["md5"].lower() for r in json.loads(data.decode("utf-8-sig"))}
    with ARM.open("w") as f:
        print("#",URL,"sha256",hashlib.sha256(data).hexdigest(),file=f)
        for md in sorted(members.intersection(d.keys)):
            print(md,file=f)


def panels(d):
    # Gachi includes both repeated single fingers and repeated grips.
    # It cannot disambiguate JACK from CHORD and never votes for CHORD alone.
    arm=np.isin(d.keys,ARM.read_text().splitlines()[1:])
    assert arm.sum()==407
    notes=np.zeros_like(d.tags)
    with (HERE.parent/"compound/community-tags.tsv").open() as f:
        for r in csv.DictReader(f,delimiter="\t"):
            for a in r["mentioned"].split(","):
                if a in NAMES:
                    notes[d.index[r["md5"]],NAMES.index(a)]=True
    return arm,notes


def blind(d):
    keep=d.other & (d.c.split=="holdout") & ~np.isin(d.c.family,d.c.family[prior(d)])
    assert set(d.c.family[keep]).isdisjoint(d.c.family[prior(d) | (d.c.split=="development")])
    return keep


def select(d):
    old=prior(d)
    arm,_=panels(d)
    labeled=d.tags.any(1)
    dev=d.other & (d.c.split=="development")
    final=d.other & (d.c.split=="holdout")
    assert set(d.c.family[dev]).isdisjoint(d.c.family[final])
    live=(d.hard>=3)&(d.hard<27)
    new=~old & (d.other & live | final & labeled)
    for a,n in [(3,190),(2,180),(0,210),(5,40)]:
        group=np.flatnonzero(~old & dev & d.tags[:,a])
        def key(i):
            return hashlib.sha256(("field53/"+d.c.family[i]+d.keys[i]).encode()).digest()
        new[sorted(group,key=key)[:n]]=True
    assert new.sum()==1026
    new|=~old & d.other & arm
    new|=blind(d) & panels(d)[1].any(1)
    assert new.sum()==1435
    assert not (new & (old | ~d.other)).any()
    return new


if __name__=="__main__":
    d=Study()
    if len(sys.argv)>1:
        import_arm(d,Path(sys.argv[1]))
    new=select(d)
    arm,notes=panels(d)
    for label in ["development","holdout","reserved"]:
        use=new & (d.c.split==label)
        print(label,use.sum(),"table",d.tags[use].sum(0),"also mentioned",
              (d.tags[use]&notes[use]).sum(0),"arm",arm[use].sum())
    print("new",new.sum(),"known HARD",sum(d.other & (d.hard>=3) & (d.hard<27)))


def coverage(d):
    # Added after the primary evaluation. Related to the user's examples.
    # Finish the known 3..26.xx rows without expanding either panel.
    add=(d.hard>=3)&(d.hard<27)&~(prior(d)|select(d))
    assert add.sum()==4 and not d.other[add].any()
    return add


def timed(d):
    return prior(d)|select(d)|coverage(d)
