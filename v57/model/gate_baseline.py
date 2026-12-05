"""Add independently enforced axis/explicit-pair baseline gates before fits."""
import argparse
import json
from pathlib import Path
import numpy as np
from data import load,sha
from prepare import save_once
from metrics import AXES,SIX,evaluate

HERE=Path(__file__).resolve().parent


def main(args):
    d=load(args.private,args.metadata)
    mismatch=json.loads((args.private/"baseline-mismatches.json").read_text())
    lookup={r["md5"] for r in d["rows"]};old={r["md5"] for r in d["historical_rows"]};sp={r["md5"] for r in d["specialist_rows"]}
    overlap={k:v for k,v in d["baseline"]["historical144_native_six_plus_archived_stamina_soflan"].items() if k in d["inputs"]["catalogue2640"]}
    diffs=np.array([np.abs(np.asarray(v)-d["inputs"]["catalogue2640"][k]) for k,v in overlap.items()])
    report={"schema":"v57-axis-gates-baseline-amendment-1","old_baseline_retained_sha256":sha(HERE/"baseline.json"),
            "metrics_source_sha256":sha(HERE/"metrics.py"),
            "current91":evaluate(d["base"],d["rows"],d["groups"]),
            "historical97":evaluate(d["historical_base"],d["historical_rows"],d["historical_groups"]),
            "expanded144_current_catalogue_overlap":{"charts":len(overlap),"axis_mismatch_counts":dict(zip(AXES,(diffs>1.e-9).sum(0).tolist())),
                                                    "axis_max_abs_difference":dict(zip(AXES,diffs.max(0).tolist()))},
            "clock_reconstruction_mismatches":{AXES[int(j)]:{"charts":len(rows),
                "max_abs_difference":max([abs(r["native"]-r["catalogue"]) for r in rows] or [0.]),
                "current91_members":sum(r["md5"] in lookup for r in rows),
                "historical97_members":sum(r["md5"] in old for r in rows),
                "specialist47_members":sum(r["md5"] in sp for r in rows)} for j,rows in mismatch.items()},
            "catalogue_baseline_replaced_with_clock_predictions":False,
            "new_gates":"Each declared axis below80 shortfall mean/p90/max and count, each explicit J/C/T pair group regret mean/p90/max and count.",
            "no_new_numeric_human_targets":True,"actual_fits":0}
    save_once(HERE/"baseline-axis-gates.json",report)
    print(json.dumps({"axis_gate_baseline_saved":True,"current91":91,"historical97":97,"actual_fits":0}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("metadata",type=Path);main(p.parse_args())
