"""Build a public, aggregate-only ledger from completed private checkpoints."""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path

from train import HERE, atomic, dump, sha


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private",type=Path)
    a=cli.parse_args()
    rows=[]; specifications={}; totals={"candidate":0,"excluded_numerical_pilot":0,
                                       "S_reproduction":0,"R_reproduction":0}
    for path in sorted((HERE/"results").glob("*.json")):
        result=json.loads(path.read_text())
        if "checkpoint_directory" not in result:continue
        root=a.private/result["digest"]
        checkpoint=root/"oof.npz"
        assert sha(checkpoint)==result["prediction_sha256"]
        role=("S_reproduction" if result["model"]=="S" else
              "excluded_numerical_pilot" if result.get("selection_excluded") else "candidate")
        events_path=root/"fit-events.json"
        if events_path.exists():
            events=json.loads(events_path.read_text())
            counter={"R_reproduction":sum(v["lamp_fits"] for v in events if v["role"]=="R_reproduction"),
                     role:sum(v["lamp_fits"] for v in events if v["role"]!="R_reproduction")}
            actual=sum(counter.values())
            assert actual==result["cumulative_executed_lamp_fits_including_R"]
            event_sha=sha(events_path)
        else:
            # The first exact S reproduction preceded the per-lamp ledger.
            assert result["model"]=="S"
            actual=result["newly_executed_lamp_fits_including_R"]
            assert actual==20
            counter={"S_reproduction":10,"R_reproduction":10}
            event_sha=None
        for k,v in counter.items():totals[k]+=v
        m=result["metrics"]
        rows.append([result["model"],role,result["repeat"],result.get("kernel_mode","concat"),
                     result["strength"],"/".join(map(str,result["features"])),
                     counter.get(role,0),counter.get("R_reproduction",0),actual,
                     *[m[g]["mae"] for g in ("easy","hard","gap")],
                     *[m[g]["strict"] for g in ("easy","hard")],
                     *[m[g]["p90"] for g in ("easy","hard")],
                     result["digest"],event_sha or "initial-completion-result",sha(path)])
        spec={k:result[k] for k in ("model","spec","strength","features","extra_sha256")}
        spec.update(kernel_mode=result.get("kernel_mode","concat"),role=role)
        if result["model"] in specifications:
            assert specifications[result["model"]]==spec
        specifications[result["model"]]=spec
    head=["model","role","split","kernel","strength","coordinates","model_lamp_fits",
          "shared_R_reproduction_fits","all_actual_fits","easy_mae","hard_mae","gap_mae",
          "easy_strict","hard_strict","easy_p90","hard_p90","checkpoint_digest",
          "fit_event_sha256","completed_result_sha256"]
    stream=io.StringIO();csv.writer(stream,delimiter="\t",lineterminator="\n").writerows([head,*rows])
    atomic(HERE/"results"/"fit-ledger.tsv",stream.getvalue().encode())
    control=HERE/"native/additive-controls.json"
    additional=json.loads(control.read_text())["completed_control_lamp_fits"] if control.exists() else 0
    summary=dict(completed_configuration_split_executions=len(rows),
                 distinct_valid_candidate_specifications=sum(v["role"]=="candidate" for v in specifications.values()),
                 distinct_excluded_numerical_pilot_specifications=sum(v["role"]=="excluded_numerical_pilot" for v in specifications.values()),
                 completed_lamp_fits=totals,additional_zero_kernel_reproduction_lamp_fits=additional,
                 total_actual_lamp_fits=sum(totals.values())+additional,
                 configurations=list(specifications.values()),
                 actual_fit_definition="One completed lamp learn() solve. Multiple responses and internal IRLS steps are not multiplied; prediction-only mixtures or recombinations are not fits.",
                 shared_R_policy="Count each actual cached R solve once at its creator, including source-key-invalidated verification reproductions.",
                 numerical_pilot_policy="30 initial lamp fits excluded for a rare-error-tail defect identified before error inspection; retained as actual work, never used for selection.",
                 privacy="No per-chart prediction/target, player record, ability or auxiliary label is included.")
    dump(HERE/"results"/"execution.json",summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ("configurations",)},ensure_ascii=False))


if __name__=="__main__":main()
