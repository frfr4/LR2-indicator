"""Freeze corrected native clocks and the predeclared six physical additions."""
import argparse
from collections import defaultdict
import gzip
import json
from pathlib import Path
import numpy as np
from prepare import save_once,sha
from data import load
from balance_qp import prior,predict
from metrics import TARGETS,PRESERVED,metric,specialist_state,spread

HERE=Path(__file__).resolve().parent


def rows(path):
    if path.suffix==".gz":
        with gzip.open(path,"rt") as f:return [json.loads(line) for line in f]
    return [json.loads(line) for line in path.read_text().splitlines()]


def key(row):return (row["id"],row["layout"],row["device"],row["rate"])


def main(args):
    d=load(args.private,args.metadata);m=args.motion
    files={"source_clock8":m/"source-eight.jsonl.gz","clock_six":m/"clock-six.jsonl.gz",
           "source_original_matrix":m/"source-original-matrix.jsonl","source_synthetic_matrix":m/"source-synthetic-matrix.jsonl",
           "legacy_original_matrix":m/"original-matrix.jsonl","legacy_synthetic_matrix":m/"synthetic-matrix.jsonl",
           "legacy_TOTAL_guards":m/"total-controls.jsonl"}
    native={r["id"]:r for r in rows(files["source_clock8"])}
    six={r["id"]:r for r in rows(files["clock_six"])}
    if set(native)!=set(d["features"]) or set(six)!=set(native) or len(native)!=2835:raise ValueError("Corrected clock cohort differs")
    features={}
    for md,r in native.items():
        f=six[md]
        if not np.allclose(np.mean(f["features6_by_device"],axis=0),f["features6_mean"],rtol=0.,atol=1.e-12):
            raise ValueError("Two-device physical mean differs")
        features[md]=r["features"]+f["features6_mean"]
    source_rows=rows(files["source_original_matrix"])+rows(files["source_synthetic_matrix"])
    old_rows=rows(files["legacy_original_matrix"])+rows(files["legacy_synthetic_matrix"])+rows(files["legacy_TOTAL_guards"])
    old={key(r):r for r in old_rows}
    if len(source_rows)!=1224 or len({key(r) for r in source_rows})!=1224:raise ValueError("Corrected native matrix incomplete")
    # Some assembly versions include the two TOTAL originals already. An exact
    # duplicate in the baseline source is permitted only when all values agree.
    for r in old_rows:
        if old[key(r)]!=r:raise ValueError("Conflicting duplicate baseline control")
    if set(map(key,source_rows))!=set(old):raise ValueError("Native source comparison cohort differs")
    pooled=defaultdict(list)
    for r in source_rows:pooled[(r["id"],r["layout"],r["rate"])].append(r)
    control=[]
    for _,group in sorted(pooled.items()):
        if len(group)!=2 or {r["device"] for r in group}!={"keyboard","controller"}:raise ValueError("Incomplete hardware pair")
        average=np.mean([r["new_features6"] for r in group],axis=0).tolist()
        for r in group:
            b=old[key(r)]
            if any(r["baseline8"][j]!=b["baseline8"][j] for j in PRESERVED) or r["lamps"]!=b["lamps"]:
                raise ValueError("Source repair changes another axis or S lamps")
            control.append({**r,"features14":r["features8"]+average,
                "normal_features14":r["normal_features8"]+average,
                "legacy_raw_JCT":b["raw_JCT"],"legacy_baseline8":b["baseline8"],
                "legacy_normal_raw_JCT":b.get("normal_raw_JCT"),
                "legacy_lamps":b["lamps"]})
    saved_controls=json.loads((args.private/"controls.json").read_text())
    data={"schema":"v57-balance-source-and-physical-inputs-1","features14":features,"controls":control,
          "source_sha256":{k:sha(p) for k,p in files.items()},"original_input_sha256":sha(args.private/"inputs.json"),
          "metadata_sha256":d["baseline"]["metadata_sha256"],"neutral_guard_ids":saved_controls["neutral_guard_ids"],
          "native_original_paths":saved_controls["native_original_paths"],"layouts":saved_controls["layouts"],
          "corrected_source_root":str(m/"source-candidate"),"device_pool":"two hardware observations mean, same source layout; no label replication"}
    save_once(args.private/"balance-inputs.json",data)
    target=lambda seq:np.array([features[r["md5"]] for r in seq])
    source91,_=predict(d["base"],target(d["rows"]),prior(14))
    source97,_=predict(d["historical_base"],target(d["historical_rows"]),prior(14))
    specs,_=predict(d["specialist_base"],target(d["specialist_rows"]),prior(14))
    catalogue,_=predict(d["catalogue_base"],np.array([features[md] for md in d["catalogue_ids"]]),prior(14))
    report={"schema":"v57-balance-input-manifest-1","private_input_sha256":sha(args.private/"balance-inputs.json"),
            "source_sha256":data["source_sha256"],"clock_charts":2835,"catalogue_charts":2640,"control_conditions":1224,
            "control_original_or_fixture_ids":len({r["id"] for r in control}),"new_physical_terms":6,"native_terms":8,
            "R3_dimensions":8,"R4_dimensions":14,"new_six_prior":[0.]*6,"hardware_mean_used_for_runtime":True,
            "source_only_current91":metric(source91,d["rows"]),"source_only_historical97":metric(source97,d["historical_rows"]),
            "source_only_specialists47":{k:int(v.sum()) for k,v in specialist_state(specs).items()},
            "source_only_catalogue_delta":{str(j):spread(catalogue[:,j]-d["catalogue_base"][:,j]) for j in TARGETS},
            "source_only_five_preserved_catalogue_values_equal":bool(np.array_equal(catalogue[:,PRESERVED],d["catalogue_base"][:,PRESERVED])),
            "source_native_five_preserved_axes_and_lamps_equal":True,
            "prior_centre":"repaired physical source with deployed coefficients; not promoted to adopted baseline",
            "new_balance_fits":0,"R1_R2_fits_already_completed":12,"original_source_microsecond_precision_limitation_disclosed":True}
    save_once(HERE/"balance-input-manifest.json",report)
    print(json.dumps({"balance_inputs_ready":True,"source91":report["source_only_current91"]["winner_agreement"],
                      "source97":report["source_only_historical97"]["winner_agreement"],"source47":report["source_only_specialists47"],"fits":0}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("motion",type=Path);p.add_argument("metadata",type=Path);main(p.parse_args())
