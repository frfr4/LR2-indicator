"""과거 평가, 지정 예시, 검토된 원곡군과 현재 30개의 MD5를 새 개발에서 격리한다."""
import argparse
from collections import Counter,defaultdict
import csv
import hashlib
import json
from pathlib import Path
import os
import tempfile

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[2]
SEED = "OpenLR2/radarlearn/20261204/v1/"
ROLES = ("train","select","confirm","legacy_eval","blind30")


def read(p, sep="\t"):
    with p.open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,delimiter=sep))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def write(p, fieldnames, values):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",newline="",dir=p.parent,delete=False) as out:
        tmp=Path(out.name)
        writer=csv.DictWriter(out,fieldnames=fieldnames,delimiter="\t",lineterminator="\n")
        writer.writeheader()
        writer.writerows(values)
    try:
        os.link(tmp,p)
    except FileExistsError:
        if sha(p)!=sha(tmp):
            raise ValueError(f"이미 고정된 입력과 다릅니다 {p}")
    finally:
        tmp.unlink()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    args=ap.parse_args()
    private=args.private.resolve()
    dest=private/"radarlearn-20261204/data"
    oldpath=private/"blind30-followup-20261204/techgrip/splits.tsv"
    tpath=private/"tabletransfer/splits.tsv"
    native=private/"tabletransfer/native.tsv"
    old=read(oldpath)
    family_rows=read(tpath)
    family={r["md5"]:r["family"] for r in family_rows}
    # The fixed tabletransfer splitter already connected the entire old catalogue by legacy family.
    # Also union families reported by the more recent full catalogue + key-sound splitter.
    parents={f:f for f in family.values()}
    def find(k):
        while k!=parents[k]:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    labels={}
    for r in old:
        key=family[r["md5"]]
        a,b=sorted((find(key),find(labels.setdefault(r["family"],key))))
        parents[b]=a
    family={m:find(f) for m,f in family.items()}
    blind={r["MD5"] for r in read(V53/"tabletransfer/blind30/v53s.csv",",")}
    cohorts=defaultdict(set)
    for flag in ("held","special","arm","user"):
        cohorts[flag]={r["md5"] for r in old if r[flag]=="1"}
    for r in read(V53/"review/round1.tsv"): cohorts["review101"].add(r["md5"])
    for r in read(V53/"independent/examples.tsv"): cohorts["examples"].add(r["md5"])
    cohorts["prior_external"]={r["md5"] for r in json.loads((private/"coverage/sources.json").read_bytes())["charts"]}
    cohorts["prior_table_gauge"]={r["md5"] for r in family_rows if r["role"] not in ("historical_train","new_train")}
    memberships=defaultdict(set)
    for flag,keys in cohorts.items():
        for md in keys: memberships[family[md]].add(flag)
    blindfam={family[md] for md in blind}
    raw=sorted(r["md5"] for r in read(native))
    assert len(raw)==len(set(raw))==6420
    assert tuple(len(cohorts[k]) for k in ("held","special","arm","review101","examples"))==(428,363,397,101,2)
    fields=("md5","family","role","fold","blind30","blind30_family","legacy_family","blocked_by")
    rows=[]
    for md in raw:
        fam=family[md]; h=hashlib.sha256((SEED+fam).encode()).digest()
        group=int.from_bytes(h[:4],"big")%100
        why=memberships.get(fam,set())
        if fam in blindfam: role="blind30"
        elif why: role="legacy_eval"
        elif group<70: role="train"
        elif group<85: role="select"
        else: role="confirm"
        rows.append(dict(md5=md,family=fam,role=role,fold=int.from_bytes(h[4:8],"big")%5,blind30=int(md in blind),
                         blind30_family=int(fam in blindfam),legacy_family=int(bool(why)),blocked_by=",".join(sorted(why))))
    assert len({(r["family"],r["role"]) for r in rows})==len({r["family"] for r in rows})
    assert sum(r["blind30"] for r in rows)==30
    write(dest/"charts.tsv",fields,rows)
    for role in ROLES:
        write(dest/role/"charts.tsv",fields,(r for r in rows if r["role"]==role))
    info=dict(version=1,seed=SEED,rows=len(rows),charts_by_role=Counter(r["role"] for r in rows),
              families_by_role=Counter(role for _,role in {(r["family"],r["role"]) for r in rows}),
              excluded_by_id={k:len(v) for k,v in cohorts.items()},blind_family=len(blindfam),
              sha256={p.name:sha(p) for p in (dest/"charts.tsv",native)},prior_split_sha256=sha(tpath),
              techgrip_masks_sha256=sha(oldpath))
    (dest/"split.json").write_text(json.dumps(info,indent=2)+"\n")
    print(json.dumps(info))


if __name__=="__main__":
    os.umask(0o077)
    main()
