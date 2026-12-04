"""비공개 동결 예측에서 공개 가능한 집계만 출력한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sqlite3
import sys


def table(file):
    with file.open() as f:
        return {r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}


def scores(path):
    with sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True) as db:
        return {k:list(map(float,v.split())) for k,v in db.execute("SELECT md,vals FROM results")}


def full_speed(private, work):
    home=scores(work/"home.sqlite")
    other=scores(work/"other.sqlite")
    checked=scores(work/"check.sqlite")
    if home.keys()!=other.keys() or len(home)!=7188:raise ValueError("속도 검산 범위가 다릅니다.")
    sequences={k:home[k]+other[k] for k in home}
    if any(len(seq)!=18 for seq in sequences.values()):raise ValueError("여섯 배치 × 세 속도 누락")
    for k in checked:
        if sequences[k]!=checked[k]:raise ValueError("독립 직접 C++ 대조 불일치")
    orders=("1234567","7654321","1357246","6427531","1324657","7564231")
    def count(keys):
        delta=[d for k in keys for i in range(0,18,3) for a,b,c in [sequences[k][i:i+3]] for d in (b-a,c-b)]
        return {"charts":len(keys),"pairs":len(delta),"lower":sum(x<0 for x in delta),"equal":sum(x==0 for x in delta),
                "increase":sum(x>0 for x in delta),"minimum_delta":min(delta)}
    legacy={f.stem for f in (private/"tabletransfer/charts").glob("*.bms")}
    original=set(table(private/"tabletransfer/native.tsv"))
    if len(legacy)!=6350 or len(original)!=6420 or not legacy<=original<=home.keys():raise ValueError("기존 검산 범위가 다릅니다.")
    return {"all":count(home),"four_tables":count(legacy),"original6420":count(original),
            "additional768":count(home.keys()-original),"separate_native_check_values":sum(map(len,checked.values())),
            "layout_minimum":{order:min(seq[i+j+1]-seq[i+j] for seq in sequences.values() for j in (0,1))
                              for i,order in zip(range(0,18,3),orders,strict=True)}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--all-six-scored", action="store_true")
    opts=p.parse_args()
    root=opts.private.resolve()/"jackroles-20261204"
    work=root/"local"
    get=lambda name: json.loads((work/name).read_bytes())
    base=table(root/"baseline/raw-s.tsv")
    cand=table(work/"predictions.tsv")
    delta=[float(r["JACK"])-float(base[k]["jack_raw"]) for k,r in cand.items()]
    assert len(cand)==7188 and set(cand)==set(base)
    report={"frozen_sha256":hashlib.sha256((work/"frozen.json").read_bytes()).hexdigest(),
            "candidate_count":1,"train_fits":0,"sources":len(cand),
            "jack_change":{"lower_over_1e-8":sum(x < -1.e-8 for x in delta),
                           "higher_over_1e-8":sum(x > 1.e-8 for x in delta),"mean":statistics.mean(delta),
                           "median":statistics.median(delta),"minimum":min(delta),"maximum":max(delta)},
            "home":get("home.json"),"other128":get("other128.json"),
            "direct_native_comparison":get("check.json"),"synthetic_three_speeds":get("controls.json"),
            "synthetic":get("audit.json"),"clocks":get("clock-check.json")}
    if (work/"exception-check.json").is_file():
        report["clock_boundary_scores"]=get("exception-check.json")
    if opts.all_six_scored:
        report["remaining_five_layouts"]=get("other.json")
        report["full_speed"]=full_speed(opts.private.resolve(),work)
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
