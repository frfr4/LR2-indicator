"""Export aggregate execution evidence without labels, chart IDs or coefficients."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main(args):
    models=[];diagnostics=[]
    for folder in sorted((args.private/"rounds").iterdir()):
        for file in sorted(folder.glob("fit-*.json")):
            row=json.loads(file.read_text())
            record={k:row[k] for k in ("round","fold","started_utc","completed_utc","elapsed_seconds","round_lock_sha256",
                                       "optimizer_success","optimizer_status")}
            record.update(model_sha256=sha(file),actual_joint_predictor_solves=1)
            for key in ("solver_valid","max_primal_violation_points","nonnegative_minimum"):
                if key in row:record[key]=row[key]
            models.append(record)
        for file in sorted(folder.glob("LP-*.json")):
            row=json.loads(file.read_text())
            record={k:row[k] for k in ("round","fold","kind","started_utc","completed_utc","elapsed_seconds","round_lock_sha256","success","status")}
            record.update(diagnostic_sha256=sha(file),diagnostic_optimizer_calls=1);diagnostics.append(record)
    result={"schema":"v57-public-actual-execution-ledger-1","generated_utc":datetime.datetime.now(datetime.UTC).isoformat(),
            "actual_joint_predictor_solves":len(models),"diagnostic_LP_calls":len(diagnostics),
            "total_optimizer_calls":len(models)+len(diagnostics),"model_solves":models,"diagnostics":diagnostics,
            "individual_labels_coefficients_chart_ids_included":False}
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("actual_joint_predictor_solves","diagnostic_LP_calls","total_optimizer_calls")}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("output",type=Path);main(p.parse_args())
