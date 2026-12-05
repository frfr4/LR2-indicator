"""Diagnose the completed interaction model using training-only support/residuals."""
from __future__ import annotations
import os
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v53/gaugefit"))
from train import folds, auxiliary
from search import kernel
sys.path.insert(0, str(HERE))
from objectives import costs
from evaluation import cents


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(args):
    d = dict(np.load(args.previous / "dataset-corrected/development.npz", allow_pickle=False))
    candidate_f = costs(d, "MOTION_COST")
    output, support = [], []
    for split in (0, 1):
        reports = {name: json.loads((HERE / "results" / f"{name}_split{split}.json").read_text())
                   for name in ("S", "MOTION_COST")}
        pred = {name: np.load(args.private / "fits" / r["digest"] / "oof.npz", allow_pickle=False)["pred"]
                for name, r in reports.items()}
        group = folds(d, split)
        for j, name in enumerate(("easy", "hard")):
            y = d["Y"][:, j]; valid = np.isfinite(y) & (y <= 28)
            threshold = np.where(y < 25, 30, 20)
            base_error = np.abs(cents(pred["S"][:, j]) - cents(y))
            new_error = np.abs(cents(pred["MOTION_COST"][:, j]) - cents(y))
            lost = valid & (base_error < threshold) & (new_error >= threshold)
            gained = valid & (base_error >= threshold) & (new_error < threshold)
            nonzero = np.any(np.abs(d["F"][j]) > 1e-12, axis=1)
            output.append(dict(split=split, gauge=name, strict_lost=int(lost.sum()),
                strict_gained=int(gained.sum()), lost_nonzero_cost=int((lost & nonzero).sum()),
                lost_zero_cost=int((lost & ~nonzero).sum()),
                maximum_error_among_lost=float((new_error[lost] / 100).max())))
            for fold in range(5):
                _, aux = auxiliary(args.previous / "dataset-corrected", split, fold, d, group)
                train = group != fold
                use = train & np.isfinite(y)
                extra = train & ~np.isfinite(y) & np.isfinite(aux[name][:, 0])
                joint = use | extra
                f = candidate_f[j, joint]
                sq = f[:, 3:] ** 2
                effective = np.divide(sq.sum(0) ** 2, (sq ** 2).sum(0),
                                      out=np.zeros(sq.shape[1]), where=(sq ** 2).sum(0) > 0)
                row = dict(split=split, fold=fold, gauge=name, training_rows=int(joint.sum()),
                    nonzero_cost_rows=int((joint & nonzero).sum()), active_additional_columns=int((effective > 0).sum()),
                    additional_effective_support_min=float(effective[effective > 0].min()),
                    additional_effective_support_max=float(effective.max()), training_residuals={})
                for model_name in ("S", "MOTION_COST"):
                    report = reports[model_name]
                    saved = np.load(args.private / "fits" / report["digest"] / f"fold_{fold}.npz", allow_pickle=False)
                    centers = saved[f"{j}_center"]
                    assert len(centers) == int(joint.sum())
                    f_current = d["F"][j, joint] if model_name == "S" else f
                    predicted = kernel(centers, centers, report["spec"]["gamma"], report["spec"]["linear"]) @ saved[f"{j}_alpha"]
                    predicted += f_current @ saved[f"{j}_cost"]
                    target = np.where(use, y, aux[name][:, 0])[joint]
                    residual = target - predicted[:, 0]
                    implied = np.hypot(1., residual / ((1. + j) * report["spec"]["robust"]))
                    row["training_residuals"][model_name] = dict(mae=float(np.abs(residual).mean()),
                        maximum=float(np.abs(residual).max()), implied_diagonal_gt2=int((implied > 2).sum()),
                        nonzero_cost_implied_diagonal_gt2=int(((implied > 2) & nonzero[joint]).sum()))
                support.append(row)
    result = dict(schema="v55-gauge-round5-diagnosis-1", candidate="MOTION_COST",
        strict_transitions=output, training_support=support,
        interpretation="HARD nonzero-cost support is scarce relative to twelve active interaction columns; changes also reach zero-cost validation charts through refitted kernel coefficients. Training robust diagnostics are implied weights from final residuals, not stored weights of the preceding optimizer step. This is adaptive development analysis, not causal proof or independent validation.",
        new_fits=0, outside808_opened=False,
        source_sha256=sha(Path(__file__)), input_sha256=sha(args.previous / "dataset-corrected/development.npz"))
    (HERE / "adaptive-diagnosis.json").write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
    print(json.dumps({"strict_transitions": output,
        "hard_cost_support": [min(r["nonzero_cost_rows"] for r in support if r["gauge"]=="hard"), max(r["nonzero_cost_rows"] for r in support if r["gauge"]=="hard")],
        "additional_effective_support": {g: [min(r["additional_effective_support_min"] for r in support if r["gauge"]==g), max(r["additional_effective_support_max"] for r in support if r["gauge"]==g)] for g in ("easy", "hard")}}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path); p.add_argument("private", type=Path)
    main(p.parse_args())
