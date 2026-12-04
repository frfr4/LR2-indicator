"""제시 원곡과 확장된 보류 연결을 뺀 S/R/BEST 중첩 OOF를 기존 기준 절차로 다시 적합한다."""
import argparse
import csv
import fcntl
import json
import os
from collections import defaultdict
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
TT=HERE.parents[2]
sys.path.insert(0,str(TT))
import nested_s
import numpy as np


def tab(path):
    with path.open(encoding="utf8") as f:return list(csv.DictReader(f,delimiter="\t"))


def components(private):
    all_rows=tab(private/"tabletransfer/splits.tsv")
    extended=private/"radarlearn-20261204/data/external"
    links=tab(extended/"old-crosswalk.tsv")+tab(extended/"charts.tsv")
    parents={}
    def find(k):
        parents.setdefault(k,k)
        while parents[k]!=k:
            parents[k]=parents[parents[k]]
            k=parents[k]
        return k
    def union(a,b):
        x,y=find(a),find(b)
        if x!=y:parents[y]=x
    for r in all_rows:union("m"+r["md5"],"t"+r["family"])
    for r in links:union("m"+r["md5"],"r"+r["family"])
    clans=defaultdict(set)
    for r in all_rows:clans[find("m"+r["md5"])].add(r["family"])
    grouped={r["md5"]:min(clans[find("m"+r["md5"])]) for r in all_rows}
    blocked={grouped[r["md5"]] for r in all_rows if r["role"] not in ("historical_train","new_train")}
    form=private/"gauge-blind-pairs-20261204/presented.json"
    ids={md for pair in json.loads(form.read_text())["order"] for md in pair}
    six={grouped[md] for md in ids}
    if len(six)!=6 or six & blocked:raise ValueError("제시 원곡 또는 보류 연결 불일치")
    return grouped,blocked,six


def run(private):
    prepared=private/"repro/run"
    workspace=private/"review1-transfer-20261204"
    (workspace/"nested-s").mkdir(parents=True,mode=0o700,exist_ok=True)
    split=workspace/"splits.tsv"
    original=private/"tabletransfer/splits.tsv"
    if not split.exists():split.symlink_to(original)
    if split.resolve()!=original:raise ValueError("다른 분할")
    mapping,blocked,six=components(private)
    read_all=nested_s.inputs
    def reduced(prepared, groups):
        d=read_all(prepared,groups)
        family=np.array([mapping[k] for k in d["md"]])
        keep=~np.isin(family,list(blocked|six))
        stats=dict(original=len(keep),excluded_presented=int(np.isin(family,list(six)).sum()),
                   excluded_protected_connection=int(np.isin(family,list(blocked)).sum()),
                   kept=int(keep.sum()),kept_families=len(set(family[keep])),
                   excluded_families_sha256=nested_s.nested.sha("\n".join(sorted(six)).encode()),
                   kept_md_sha256=nested_s.nested.sha(d["md"][keep].tobytes()))
        nested_s.nested.atomic(workspace/"boundary.json", lambda f:f.write(nested_s.nested.canonical(stats)))
        print(stats,flush=True)
        return {k:(family[keep] if k=="family" else v[:,keep] if k in ("Z","F") else v if k=="m" else v[keep]) for k,v in d.items()}
    # 기존 26회 동일 실행 절차의 메모리 입력만 이 별도 프로세스 안에서 제한한다.
    nested_s.inputs=reduced
    os.chdir(prepared)
    try:
        with (workspace/"nested-s/.lock").open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            nested_s.execute(prepared,workspace)
    finally:
        nested_s.inputs=read_all

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    os.umask(0o077)
    run(ap.parse_args().private.resolve())
