"""Freeze the user-directed ordinal balance source and exact inputs."""
import argparse
import datetime
import json
from pathlib import Path
import shutil
import numpy as np
import scipy
from prepare import save_once,sha

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def main(args):
    private=args.private.resolve();folder=private/"rounds"/args.round/"source"
    if folder.exists():raise ValueError("Balance round already frozen")
    sources=sorted(p for p in HERE.iterdir() if p.is_file() and p.suffix in (".py",".hpp",".cpp",".md"))
    code={p.name:sha(p) for p in sources}
    inputs=("inputs.json","secondary-inputs.json","basis.jsonl.gz","baseline.json","controls.json","balance-inputs.json")
    record={"schema":"v57-user-balance-round-lock-1","round":args.round,"features":8 if args.round=="R3" else 14,
        "frozen_utc":datetime.datetime.now(datetime.UTC).isoformat(),"balance_protocol_sha256":sha(REPO/"v57/balance-protocol.md"),
        "balance_scope_sha256":sha(REPO/"v57/balance-scope.json"),"source_sha256":code,
        "private_inputs_sha256":{p:sha(private/p) for p in inputs},
        "source_repair_validation_sha256":sha(REPO/"v57/motion/source-validation.json"),
        "new_six_physical_terms_lock_sha256":sha(REPO/"v57/motion/mechanics-v2-lock.json"),
        "balance_input_manifest_sha256":sha(HERE/"balance-input-manifest.json"),
        "audit_sha256":sha(args.audit),"audit_file":args.audit.relative_to(REPO).as_posix(),
        "training_charts":91,"training_families":87,"folds":5,"planned_QP_fits":6,"planned_diagnostic_LPs":6,
        "objective":"minimum train-family physical-function change / fixed 100-point unit under ordinal constraints",
        "ordering_margin_points":.01,"function_prior_centre":"corrected source, original native coefficients, added six prices zero",
        "SLSQP":{"ftol":1.e-12,"maxiter":4000},"LP":"HiGHS feasibility only, no QP warm start",
        "all_statistics_constraints_pivots_training_only":True,
        "specialists_and_extra6_and_controls_used_in_fit":False,
        "prior_completed_predictor_fits":sum(1 for _ in (private/"fit-ledger.jsonl").open()),
        "libraries":{"numpy":np.__version__,"scipy":scipy.__version__},"product_modified":False}
    folder.mkdir(parents=True)
    for p in sources:shutil.copyfile(p,folder/p.name)
    if any(sha(folder/name)!=digest for name,digest in code.items()):raise ValueError("Frozen snapshot differs")
    save_once(HERE/"rounds"/args.round/"lock.json",record);save_once(private/"rounds"/args.round/"lock.json",record)
    print(json.dumps({"round":args.round,"features":record["features"],"lock_sha256":sha(HERE/"rounds"/args.round/"lock.json"),
                      "prior_actual_fits":record["prior_completed_predictor_fits"]}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("round",choices=("R3","R4"));p.add_argument("audit",type=Path);main(p.parse_args())
