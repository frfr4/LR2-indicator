"""Add explicit primary-secondary ordering evidence without numerical targets."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
from prepare import save_once, sha

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
TARGETS={"JACK","CHORD","TECH"}


def parse(value):return [x for x in value.replace("+",",").split(",") if x]


def summary(rows):
    pairs=[(a,b) for r in rows for a in r["primary"] for b in r["secondary"] if a!=b]
    return {"charts":len(rows),"charts_with_secondary":sum(bool(r["secondary"]) for r in rows),
            "secondary_memberships":dict(Counter(a for r in rows for a in r["secondary"])),
            "explicit_primary_secondary_pairs":len(pairs),
            "pairs_involving_target_axes":sum(a in TARGETS or b in TARGETS for a,b in pairs),
            "explicit_pair_types":{" -> ".join(p):n for p,n in sorted(Counter(pairs).items())}}


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError("Keep individual evidence private")
    inputs=json.loads((private/"inputs.json").read_text())
    source=REPO/"v53/review/round1.tsv"
    if sha(source)!=inputs["source_sha256"]["historical_primary"]:raise ValueError("Historical source changed")
    with source.open(encoding="utf-8-sig",newline="") as f:old={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    expanded=[dict(r,secondary=parse(old[r["md5"]]["secondary"])) for r in inputs["historical97"]]
    train=inputs["roles91"]
    if any(set(r["secondary"])!=set(parse(old[r["md5"]]["secondary"])) for r in train):
        raise ValueError("Secondary revision requires an explicit reconciliation")
    data={"historical97":expanded,"training91":train,"source_sha256":sha(source),
          "private_inputs_sha256":sha(private/"inputs.json")}
    save_once(private/"secondary-inputs.json",data)
    report={"schema":"v57-explicit-secondary-evidence-1","training91":summary(train),"historical97":summary(expanded),
            "common91_secondary_changes":0,"input_sha256":sha(private/"secondary-inputs.json"),
            "source_sha256":sha(source),"folds":[{"fold":f,"training":summary([r for r in train if r["fold"]!=f]),
                                                  "held":summary([r for r in train if r["fold"]==f])} for f in range(5)],
            "interpretation":"Only explicitly named primary > secondary relations; secondary is not an absolute/80% positive target. Unmentioned axes are not absence labels.",
            "additional_training_charts":0,"protected_extra6_or_specialists_used_for_training":False,
            "actual_fits":0}
    save_once(HERE/"secondary-evidence.json",report)
    print(json.dumps({"current91":report["training91"],"old97":report["historical97"]},ensure_ascii=False))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);main(p.parse_args())
