"""Freeze the bounded ordinal R5 hypothesis before its six actual fits."""
import argparse
import datetime
from pathlib import Path
import shutil
from prepare import save_once,sha

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]


def main(args):
    private=args.private.resolve();folder=private/"rounds/R5/source"
    if folder.exists():raise ValueError("R5 already frozen")
    sources=sorted(p for p in HERE.iterdir() if p.is_file() and p.suffix in (".py",".hpp",".cpp",".md"))
    code={p.name:sha(p) for p in sources}
    inputs=("inputs.json","secondary-inputs.json","basis.jsonl.gz","baseline.json","controls.json","balance-inputs.json")
    record={"schema":"v57-bounded-ordinal-round-lock-1","round":"R5","features":8,
        "frozen_utc":datetime.datetime.now(datetime.UTC).isoformat(),"balance_protocol_sha256":sha(REPO/"v57/balance-protocol.md"),
        "balance_scope_sha256":sha(REPO/"v57/balance-scope.json"),"source_sha256":code,
        "private_inputs_sha256":{p:sha(private/p) for p in inputs},
        "source_repair_validation_sha256":sha(REPO/"v57/motion/source-validation.json"),
        "balance_input_manifest_sha256":sha(HERE/"balance-input-manifest.json"),
        "audit_sha256":sha(args.audit),"audit_file":args.audit.relative_to(REPO).as_posix(),
        "training_charts":91,"training_families":87,"folds":5,"planned_predictor_fits":6,"planned_diagnostic_LPs":6,
        "coefficient_bounds":"0 <= each native physical coefficient <= deployed coefficient; no output cap",
        "hard_relations":"previously passing train primary/compound80/explicit-secondary",
        "soft_relations":"previously failing distinct train ordinal inequalities; active-family normalized squared hinge",
        "function_prior":"all training families, 3 axes, common 100-point unit, coefficient 1",
        "ordering_margin_points":.01,"SLSQP":{"ftol":1.e-12,"maxiter":4000},
        "LP":"hard-preservation feasibility only, no predictor warm start",
        "no_lambda_search":True,"all_statistics_constraints_pivots_training_only":True,
        "specialists_and_extra6_and_controls_used_in_fit":False,
        "prior_completed_predictor_attempts":sum(1 for _ in (private/"fit-ledger.jsonl").open()),
        "prior_diagnostic_LP_calls":12,"product_modified":False}
    folder.mkdir(parents=True)
    for p in sources:shutil.copyfile(p,folder/p.name)
    if any(sha(folder/name)!=digest for name,digest in code.items()):raise ValueError("R5 source snapshot differs")
    save_once(HERE/"rounds/R5/lock.json",record);save_once(private/"rounds/R5/lock.json",record)
    print({"round":"R5","lock_sha256":sha(HERE/"rounds/R5/lock.json"),"prior_predictor_attempts":record["prior_completed_predictor_attempts"]})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("audit",type=Path);main(p.parse_args())
