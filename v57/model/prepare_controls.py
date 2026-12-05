"""Freeze the completed v1 native matrix plus two neutral TOTAL guards."""
import argparse
import hashlib
import json
from pathlib import Path
from baseline import PRIOR
from controls import evaluate_controls
from prepare import save_once,sha

HERE=Path(__file__).resolve().parent
LAYOUTS=["1234567","7654321","1357246","6427531","1324657","7564231"]
GAUGE_IDS=["adc8062565ea3b203d5953d86c637d1d","90709c02ee7092b30907df62ed3bed40"]


def main(args):
    sources={"originals_v1":args.motion/"prefit-v1/original-matrix.jsonl",
             "synthetic_v1":args.motion/"prefit-v1/synthetic-matrix.jsonl",
             "neutral_guards":args.motion/"total-controls.jsonl",
             "neutral_manifest":args.motion/"total-controls-manifest.json",
             "original_manifest":args.motion/"originals.json"}
    rows=[];counts={}
    for name in ("originals_v1","synthetic_v1","neutral_guards"):
        group=[json.loads(line) for line in sources[name].read_text().splitlines()]
        counts[name]=len(group);rows.extend(dict(r,source_kind=name) for r in group)
    if counts!={"originals_v1":180,"synthetic_v1":576,"neutral_guards":72}:raise ValueError("Control denominator changed")
    guards={r["id"] for r in rows if r["source_kind"]=="neutral_guards"}
    if guards!=set(GAUGE_IDS):raise ValueError("Neutral guard identity changed")
    keys={(r["id"],r["layout"],r["device"],r["rate"]) for r in rows}
    if len(keys)!=len(rows) or len({r["id"] for r in rows})!=23:raise ValueError("Duplicated or missing matrix conditions")
    originals=json.loads(sources["original_manifest"].read_text())["originals"]
    paths=[];original_hash={}
    for r in originals:
        path=Path(r["path"]);raw=path.read_bytes()
        if hashlib.md5(raw).hexdigest()!=r["md5"] or hashlib.sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("Native original changed")
        paths.append(str(path));original_hash[path.name]=r["sha256"]
    for md in GAUGE_IDS:
        path=args.gauge_originals/(md+".bms");raw=path.read_bytes()
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError("Gauge original changed")
        paths.append(str(path));original_hash[path.name]=hashlib.sha256(raw).hexdigest()
    relations=[{"name":"longer_sustained_single","kind":"positive_difference","axis":"JACK","base":"single4","changed":"single32"},
               {"name":"longer_fixed_chord","kind":"positive_difference","axis":"CHORD","base":"fixed_pair4","changed":"fixed_pair32"},
               {"name":"nearby_chord_burden","kind":"positive_difference","axis":"JACK","base":"single4","changed":"axis_then_near_chords"},
               {"name":"remote_chord_influence","kind":"remote_influence","axis":"JACK","base":"single4","changed":"axis_then_remote_chords"},
               {"name":"remote_single_influence","kind":"remote_influence","axis":"JACK","base":"disjoint_chords","changed":"disjoint_plus_remote_single"}]
    data={"schema":"v57-controls-first-eight-native-terms-1","rows":rows,"prior":PRIOR.tolist(),"layouts":LAYOUTS,
          "neutral_guard_ids":GAUGE_IDS,"native_original_paths":paths,"original_sha256":original_hash,
          "relations":relations,"source_sha256":{k:sha(p) for k,p in sources.items()},
          "new_features6_not_used_by_R1_R2":True,"new_LN_targets":False}
    save_once(args.private/"controls.json",data)
    result=evaluate_controls(data,PRIOR)
    # A newly exposed product defect is recorded, never removed or converted
    # into permission for a candidate to violate the same hard requirement.
    if result["native_basis_raw_max_error"]>1.e-9 or result["native_basis_cent_mismatches"]:
        raise ValueError("Exact native basis reconstruction failed")
    report={"schema":"v57-first-native-control-baseline-1","private_input_sha256":sha(args.private/"controls.json"),
            "source_sha256":data["source_sha256"],"counts":counts,"native_originals":len(paths),
            "new_features6_used":False,"baseline":result,"LN_bearing_control_conditions":sum(r["LN_heads"]>0 for r in rows),
            "LN_is_learning_target":False,"new_labels":0,"candidate_fits":0,
            "scope":"v1 fixed native matrix plus normal-TOTAL two-chart safeguards; v2 event features/prefix controls receive a separate later lock"}
    save_once(HERE/"control-baseline.json",report)
    print(json.dumps({"native_control_conditions":len(rows),"baseline_passed":result["passed"],"speed":result["speed"],"fits":0},indent=2))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("motion",type=Path);p.add_argument("gauge_originals",type=Path);main(p.parse_args())
