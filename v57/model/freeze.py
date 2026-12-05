"""Freeze exact executable sources and inputs before each joint model solve."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import numpy as np
import scipy
from prepare import save_once,sha

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError("Private checkpoints must remain outside Git")
    folder=private/"rounds"/args.round/"source"
    if folder.exists():raise ValueError("Round source already frozen")
    sources=sorted(p for p in HERE.iterdir() if p.is_file() and p.suffix in (".py",".cpp",".hpp",".md"))
    inputs=("inputs.json","secondary-inputs.json","basis.jsonl.gz","baseline.json","controls.json")
    metadata=json.loads((private/"baseline.json").read_text())["metadata_sha256"]
    code={p.name:sha(p) for p in sources}
    record={"schema":"v57-joint-round-lock-1","round":args.round,
            "frozen_utc":datetime.datetime.now(datetime.UTC).isoformat(),
            "common_protocol_sha256":sha(REPO/"v57/protocol.md"),"common_baseline_sha256":sha(REPO/"v57/baseline.json"),
            "source_sha256":code,"private_inputs_sha256":{p:sha(private/p) for p in inputs},
            "metadata_sha256":metadata,
            "public_baseline_sha256":{p:sha(HERE/p) for p in ("evidence.json","secondary-evidence.json","extraction.json",
                "baseline.json","baseline-axis-gates.json","control-baseline.json","control-baseline-scope-amendment.json","native-build.json")},
            "auditor_review_sha256":sha(args.audit),"auditor_review_file":args.audit.relative_to(REPO).as_posix(),
            "training_charts":91,"training_families":87,"folds":5,"planned_joint_model_fits":6,
            "features":8,"nonnegative_coefficients":8,"initialization":"deployed physical coefficients",
            "primary_loss":"partial-label softmax, fixed 100-point unit",
            "explicit_secondary_loss":"family-weighted within-chart pair softplus" if args.round=="R2" else None,
            "prior":"0.5 times family-weighted mean three-axis physical function change squared / 100^2",
            "rms_and_prior_training_only":True,"optimizer":{"method":"L-BFGS-B","ftol":1.e-12,"gtol":1.e-8,"maxiter":4000,"maxls":50},
            "library_versions":{"numpy":np.__version__,"scipy":scipy.__version__},
            "actual_candidate_fits_before_lock":sum(1 for _ in (private/"fit-ledger.jsonl").open()) if (private/"fit-ledger.jsonl").exists() else 0,
            "native_baseline_JACK_raw_speed_failure_conditions":12,
            "JACK_absolute_no_drop_gate_waived":False,"product_modified":False}
    folder.mkdir(parents=True)
    for p in sources:shutil.copyfile(p,folder/p.name)
    if any(sha(folder/name)!=digest for name,digest in code.items()):raise ValueError("Snapshot copy differs")
    path=HERE/"rounds"/args.round/"lock.json";save_once(path,record)
    save_once(private/"rounds"/args.round/"lock.json",record)
    print(json.dumps({"round":args.round,"lock_sha256":sha(path),"source_files":len(sources),"actual_fits_before_lock":record["actual_candidate_fits_before_lock"]}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("round",choices=("R1","R2"));p.add_argument("audit",type=Path);main(p.parse_args())
