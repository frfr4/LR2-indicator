"""Freeze v55 gauge scope, hypotheses, baseline masks and metrics before fitting."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v54/gauge"))
from train_corrected import load_development
from evaluation import masks, denominators, measure, BANDS


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(args):
    target = HERE / "protocol.json"
    if target.exists():
        raise ValueError("Protocol already frozen; use a named new protocol for amendments")
    d = load_development(args.previous / "dataset-corrected/development.npz")
    baseline, counts, sources = {}, {}, []
    for split in (0, 1):
        report_path = REPO / f"v54/gauge/corrected-results/S_split{split}.json"
        report = json.loads(report_path.read_text())
        oof = args.previous / "fits-corrected" / report["digest"] / "oof.npz"
        assert sha(oof) == report["prediction_sha256"]
        with np.load(oof, allow_pickle=False) as values:
            pred = values["pred"]; md = values["md"]
        fixed = masks(d["Y"], pred)
        baseline[str(split)] = measure(pred, md, d["Y"], d["md"], d["family"], fixed)
        counts[str(split)] = denominators(fixed, d["family"])
        sources.append(dict(split=split, report_sha256=sha(report_path), prediction_sha256=sha(oof),
                            private_run=report["digest"]))
    value = dict(schema="v55-gauge-representative-learning-protocol-1",
        locked_utc=datetime.now(timezone.utc).isoformat(), candidate_fits_before_lock=0,
        baseline_product_commit="adc7813", baseline_windows_build_commit="887dbc5",
        baseline_cache_table="radar_v54_da2f46ca2ac806fe_chart", deployed_gauge="unchanged S",
        development_charts=2023, development_families=1394, reference_targets=[987, 977],
        development_sha256=sha(args.previous / "dataset-corrected/development.npz"),
        corrected_manifest_sha256=sha(args.previous / "dataset-corrected/manifest.json"),
        baseline_sources=sources, representatives_sha256=sha(HERE / "representatives.json"),
        sample_policy="Frozen corrected development only; same rows and same two five-fold family partitions for baseline and every candidate. No exclusion of failures or unfavorable rows.",
        direct_product_policy="S deployed predictions may contain training examples and are only a product/source diagnostic. Candidate selection uses identically refitted family OOF predictions, never deployed scores as targets.",
        truth_policy="Pinned public recommendation anchors; existing matching fold-only BEST auxiliary targets unchanged. BEST best lamps are not attempts; unknown layout/device is not imputed.",
        independence="Representatives and full repeated development are candidate-selection material, not independent validation. Historical outside808 stays closed; no new BEST accuracy evaluation.",
        physical_conditions="Retain all six fixed orders and both keyboard/controller feature conditions. They are feature axes of one chart, never separate training rows or claimed player options.",
        bands=[dict(name=name, low=lo, high=hi, upper_inclusive=(name=="26to28"),
                    lower_exclusive=(name=="above28")) for name, lo, hi in BANDS],
        gap_band_assignment="HARD reference value; both EASY and HARD targets must be finite",
        error_definition="Existing display cents: signed floor(abs(x)*100+0.5); gap error is HARD error minus EASY error. Unrounded per-row predictions remain private.",
        frozen_denominators=counts,
        failure_policy="Require identical MD5 order/shape and finite predictions for all 2023 rows, both gauges. Fixed truth masks determine every denominator. Missing/nonfinite predictions reject the entire candidate; empty bands are explicitly unverified.",
        gate=dict(per_split="Every EASY/HARD/gap all and fixed-band MAE,p90,maximum cannot increase; baseline-under/over membership frozen per split, its MAE cannot increase; each non-exact diagnostic lamp group strict hits and paired strict hits cannot decrease. Baseline-exact group is diagnostic only and remains in all/band denominators.",
                  epsilon=1e-9, epsilon_scope="Floating-point comparison only; no tolerance for a decreased integer hit count",
                  strict="Absolute displayed error <0.30 for reference below25, <0.20 from25 through28; above28 excluded only from strict-hit denominator, retained in error metrics.",
                  no_average_masking="Both splits pass separately; a two-split average never masks a failed split or band",
                  absolute_goal="Report actual attainment of below25 <0.30 and 25..28 <0.20 independently of relative gate passage",
                  next_stage="A development pass only permits a frozen outside/native/control evaluation; no product adoption on development alone"),
        candidates=[
            dict(name="MARGIN", round=1, hypothesis="Global log-TOTAL/cap costs may underprice the finite miss allowance near the EASY 20-to-80 recovery boundary.",
                 change="Append one signed easy cost: log1p(B_default)-log1p(B_actual), B_T=max(1.2*T-60,0)/(4.8+1.2*T/heads). This is a whole-course perfect-pass miss allowance, not the exact time-ordered gauge. Existing three costs and all163 neutral coordinates are retained; HARD appended cost is zero.",
                 reason="HeartToHeart TOTAL66 and high-TOTAL representatives expose opposite signed recovery costs; prior 32/64 absorbing feature trials did not alter this cost basis."),
            dict(name="MOTION_COST", round=2, hypothesis="The same positive gauge price for smooth, bursty, repeated-finger and scratch-heavy charts can misprice actual loss sensitivity.",
                 change="Retain signed original F and append F_k times each nonnegative neutral motion descriptor. Per device average over six layouts: log1p(suffixEffort/(fourthEffort+1)) for EASY or log1p(eighthEffort/(meanEffort+1)) for HARD; log1p(fourthReturn)/(1+log1p(fourthEffort)); log1p(fourthWheel)/(1+log1p(fourthEffort)). Retain nonnegative learned cost coefficients. No positive-part clipping of F; additional cost vanishes at nominal F=0.",
                 reason="Heart/Liberte contrasting low TOTAL and Gun's scratch-heavy original; prior joint-layout kernel additions were distinct from constrained signed gauge-cost interactions."),
            dict(name="RECOVERY_LINK", round=3, hypothesis="Log-gap supervision can discount large absolute EASY/HARD separation errors in sustained versus recoverable charts.",
                 change="Only recovery-advantage head target changes from log(gap+0.05) to inverse_softplus(gap+0.05); inference uses stable softplus instead of exp. Same kernels, four IRLS iterations, 0.5 residual scale, paired training anchors and nonnegative cost coefficients. Softplus is positive and unbounded with a linear high tail, not a score cap.",
                 reason="Selected representatives show persistent gauge-gap errors; no new simulation path or kernel-strength search."),
            dict(name="MARGIN_LINK", round=4, hypothesis="Near-threshold recovery price and the recovery-link scale may interact.",
                 change="Exact combination of the frozen MARGIN and RECOVERY_LINK definitions, with no post-result coefficient/strength tuning.",
                 rule="Run after rounds1-3 and record earlier failures; any revised configuration would need a new timestamped protocol before fitting.")],
        unchanged="S/R blend, kernel, ridge, neutral163 inputs, original auxiliary targets, player weights, original physical gauge clamps and original product files",
        planned_actual_lamp_fits=dict(baseline_S=20, baseline_R=20, each_candidate=20, candidates=4, total=120),
        source_sha256={p.name: sha(p) for p in (Path(__file__), HERE / "evaluation.py", HERE / "representatives.py")})
    target.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)+"\n")
    (HERE / "baseline-metrics.json").write_text(json.dumps(dict(schema="v55-gauge-frozen-baseline-metrics-1",
        metrics=baseline, new_fits=0, reused_prior_lamp_predictions=20, protocol_sha256=sha(target)), indent=2, sort_keys=True)+"\n")
    print(json.dumps(dict(protocol_sha256=sha(target), charts=2023, families=1394, candidate_fits=0)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("previous", type=Path)
    main(p.parse_args())
