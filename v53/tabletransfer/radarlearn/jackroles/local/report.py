"""비공개 동결 예측에서 공개 가능한 집계만 출력한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics
import sys


def table(file):
    with file.open() as f:
        return {r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}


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
    if opts.all_six_scored:
        report["remaining_five_layouts"]=get("other.json")
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
