"""Publish actual completed lamp fits and aggregate gates from saved artifacts."""
import argparse
from collections import Counter
import csv
from datetime import datetime,timezone,timedelta
import hashlib
import io
import json
from pathlib import Path
import numpy as np

HERE=Path(__file__).resolve().parent
ORDER=("S","FP_CONTROL","RETURN_GRIP","HAND_SKEW","PERSIST_RECOVERY","MOTION_ALL","HAND_REPLACEMENT")
KEYS=("mean","scale","center","alpha","cost")

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
def model_sha(arrays,prefix):
    h=hashlib.sha256()
    for key in KEYS:
        a=arrays[prefix+key];h.update(key.encode());h.update(str(a.dtype).encode())
        h.update(np.asarray(a.shape,np.int64).tobytes());h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()

def main(args):
    totals=Counter();rows=[];runs=[];models={}
    for name in ORDER:
        reports=[]
        for split in (0,1):
            path=HERE / "results" / f"{name}_split{split}.json"
            if not path.exists():continue
            report=json.loads(path.read_text());root=args.private / "fits" / report["digest"]
            events=json.loads((root / "fit-events.json").read_text())
            assert len(events)==report["cumulative_executed_lamp_fits"]
            assert sha(root / "oof.npz")==report["prediction_sha256"]
            local=Counter()
            for event in events:
                assert event["lamp_fits"]==1
                local[event["role"]]+=1;totals[event["role"]]+=1
                checkpoint=root / f"fold_{event['fold']}.npz"
                j=0 if event["gauge"]=="easy" else 1
                prefix=("R_" if event["role"]=="R_reproduction" else "S_")+str(j)+"_"
                with np.load(checkpoint,allow_pickle=False) as a: coefficient_sha=model_sha(a,prefix)
                rows.append(dict(finished_ns=event["finished_ns"],
                    finished_KST=datetime.fromtimestamp(event["finished_ns"]/1e9,timezone(timedelta(hours=9))).isoformat(timespec="microseconds"),
                    model=name,split=split,fold=event["fold"],gauge=event["gauge"],role=event["role"],
                    checkpoint_directory=report["digest"],checkpoint_sha256=sha(checkpoint),model_arrays_sha256=coefficient_sha))
            runs.append(dict(model=name,split=split,actual_lamp_fits=dict(local),checkpoint=report["digest"],
                source_result_sha256=sha(path),events_sha256=sha(root / "fit-events.json")))
            reports.append(report)
        if len(reports)==2:
            models[name]=dict(
                mean_MAE={g:float(np.mean([r["metrics"][g]["all"]["mae"] for r in reports])) for g in ("easy","hard","gap")},
                failed_metric_conditions=sum(len(r["development_gate"]["failures"]) for r in reports),
                causal_comparisons=sum(r["causal_controls"]["comparisons"] for r in reports),
                causal_raises=sum(r["causal_controls"]["raises"] for r in reports),
                maximum_positive_neutral_control_change=max(r["causal_controls"]["maximum_positive_change"] for r in reports),
                development_and_causal_passed=all(r["adoption_gate_passed"] for r in reports),
                product_adopted=False,
                per_split=[dict(split=r["split"],metrics=r["metrics"],failed_conditions=r["development_gate"]["failures"],
                                causal_controls=r["causal_controls"]) for r in reports])
    rows.sort(key=lambda r:r["finished_ns"])
    fields=("finished_ns","finished_KST","model","split","fold","gauge","role","checkpoint_directory","checkpoint_sha256","model_arrays_sha256")
    out=io.StringIO();writer=csv.DictWriter(out,fields,delimiter="\t",lineterminator="\n")
    writer.writeheader();writer.writerows(rows);(HERE / "fit-ledger.tsv").write_text(out.getvalue())
    actual_events=sum(len(json.loads(path.read_text())) for path in (args.private / "fits").glob("*/fit-events.json"))
    assert actual_events==len(rows),"Unreported or incomplete executed fits"
    value=dict(schema="v56-actual-neutral-motion-execution-1",actual_lamp_fits=len(rows),by_role=dict(totals),
        initial_candidate_specifications=4,completed_motion_candidate_specifications=sum(n not in ("S","FP_CONTROL") for n in models),
        completed_model_split_runs=len(runs),models=models,runs=runs,
        ledger_sha256=sha(HERE / "fit-ledger.tsv"),source_sha256=sha(Path(__file__)),
        unit="One completed lamp-model fit; paired recovery head and robust iterations are not additional fits. Each neutral candidate is2splits×5folds×2lamps=20.",
        all_fold_coefficients_saved=True,models_saved=len(rows),outside808_accuracy_evaluations=0,new_human_accuracy_evaluations=0,
        Windows_builds=0,product_integrations=0,
        original_baseline="S; FP_CONTROL remains a distinct optimizer control, never substituted as productbaseline.")
    dump(HERE / "execution.json",value)
    print(json.dumps(dict(actual_lamp_fits=len(rows),by_role=dict(totals),models={k:{q:v[q] for q in ("mean_MAE","failed_metric_conditions","causal_raises")} for k,v in models.items()})))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);main(p.parse_args())
