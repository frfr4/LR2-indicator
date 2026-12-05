"""Seal the completed five-candidate research record; never install a model."""
from datetime import datetime,timezone,timedelta
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

execution=json.loads((HERE/"execution.json").read_text())
verification=json.loads((HERE/"verification.json").read_text())
expected={"R_reproduction":20,"S_reproduction":20,"fixed_price_control":20,"neutral_motion_candidate":100}
assert execution["by_role"]==expected and execution["actual_lamp_fits"]==160
assert verification["lamp_models_replayed"]==160 and verification["frozen_price_matrices_exact"]==120
assert verification["raw_prediction_maximum_difference"]==verification["assembled_prediction_maximum_difference"]==0
candidates=[name for name in execution["models"] if name not in ("S","FP_CONTROL")]
assert len(candidates)==5 and all(not execution["models"][name]["development_and_causal_passed"] for name in candidates)
paths=sorted(p for folder in (HERE,REPO/"v56/motion") for p in folder.rglob("*")
    if p.is_file() and p.suffix in (".py",".cpp",".md",".json",".tsv") and p.name!="completion.json")
value=dict(schema="v56-neutral-motion-learning-completion-1",
    completed_KST=datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
    status="five neutral-motion candidates rejected; keep adopted v54/S",
    actual_lamp_fits=160,by_role=expected,completed_candidate_specifications=5,
    new_human_accuracy_evaluations=0,historical_outside808_evaluations=0,
    Windows_builds=0,product_integrations=0,product_coefficients_changed=0,
    all160_saved_models_replayed_exactly=True,all120_price_matrices_match_original_S_folds=True,
    candidate_failed_metric_conditions=sum(execution["models"][name]["failed_metric_conditions"] for name in candidates),
    candidate_causal_comparisons=40,candidate_causal_raises=sum(execution["models"][name]["causal_raises"] for name in candidates),
    failed_scope="Repeated conditional lamp development and OOF-neutral controls; no independent human/LN validation. Native final candidate integration was not reached.",
    artifact_sha256={str(p.relative_to(REPO)):sha(p) for p in paths})
(HERE/"completion.json").write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)+"\n")
print(json.dumps({k:value[k] for k in ("actual_lamp_fits","completed_candidate_specifications","candidate_failed_metric_conditions","candidate_causal_raises")}))
