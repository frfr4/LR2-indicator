"""Native evaluation of the fixed recovery-block candidate on the old panels.

The original 97-primary/47-specialist evidence is reused unchanged. Every
available supported original is retained, including native-S/catalog
discrepancies. No fitting or candidate selection is performed here. Chart IDs,
per-chart predictions, original routing and judgments remain in private files.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from decimal import Decimal
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time


HERE = Path(__file__).resolve().parent
EXPECTED_BINARY = "030f6d7a2e9ea6fa0b593aa46c7afe2b7de550487245495f3ff547dba538e99f"
EXPECTED_HEADER = "e4dd4ad48ac30ca04eedf8ee8439f9dcb870f0f6739ac1da6c611724282be763"
PRIOR_U_BINARY = "dbfc92a6155238f9c4067c280a0671b5ecb14ebe56f7089efb85d5ef0300c1b4"
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
SIX = (0, 1, 2, 3, 4, 6)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


def write_once(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Refusing to replace a fixed evaluation file: " + path.name)
    else:
        with path.open("xb") as f:
            f.write(data)


def table(path, header=True):
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8-sig", newline="") as f:
        return list((csv.DictReader if header else csv.reader)(f, delimiter="\t"))


def finite(value):
    if isinstance(value, dict):
        return all(finite(v) for v in value.values())
    if isinstance(value, list):
        return all(finite(v) for v in value)
    return not isinstance(value, float) or math.isfinite(value)


def spread(values):
    values = sorted(float(x) for x in values)
    return {"n": len(values), **({"mean": statistics.fmean(values), "median": statistics.median(values),
                                  "min": values[0], "max": values[-1]} if values else {})}


def leaders(value, indices):
    high = max(value[i] for i in indices)
    return tuple(AXES[i] for i in indices if value[i] == high)


def changes(keys, before, after):
    keys = list(keys)
    out = {"charts": len(keys), "jack_change": spread(after[k][3] - before[k][3] for k in keys),
           "display_increases": sum(after[k][3] > before[k][3] for k in keys),
           "display_decreases": sum(after[k][3] < before[k][3] for k in keys)}
    for name, indices in (("six_axes", SIX), ("eight_axes", tuple(range(8)))):
        shifts = Counter()
        for k in keys:
            a, b = leaders(before[k], indices), leaders(after[k], indices)
            if a != b:
                shifts["+".join(a) + " -> " + "+".join(b)] += 1
        out[name] = {"leader_set_changes": sum(shifts.values()), "transitions": dict(sorted(shifts.items()))}
    return out


def run(private, workers):
    private = private.resolve()
    if private.is_relative_to(HERE.parents[1]):
        raise ValueError("Native per-chart output must be outside Git")
    root = private / "jackcalibration-20261205"
    panel_file = root / "regression-panel.json"
    panel = json.loads(panel_file.read_text())
    binary = root / "tools/recovery_probe"
    if sha(binary) != EXPECTED_BINARY or sha(HERE / "recovery_pressure.hpp") != EXPECTED_HEADER:
        raise ValueError("The requested frozen native candidate changed")
    work = root / "recovery-regression-native"
    prior_work = root / "regression-native"
    prior_summary = json.loads((prior_work / "summary.json").read_text())
    if prior_summary["native_binary_sha256"] != PRIOR_U_BINARY or prior_summary["completed_originals"] != 144:
        raise ValueError("The first 144-chart native S baseline is missing or changed")
    rawdir = work / "rows" / EXPECTED_BINARY
    rawdir.mkdir(parents=True, exist_ok=True)
    sources = {
        "primary": HERE.parent / "review/round1.tsv",
        "specialists": HERE.parent / "returns/results/specialists.tsv",
        "catalog": HERE.parent / "fingering/results/charts-v53s.tsv.gz",
        "raw_s": HERE.parent / "balance/results/speed.tsv.gz",
    }
    if sha(sources["primary"]) != panel["source_evidence"]["prior_public_primary"]["sha256"]:
        raise ValueError("Historical primary evidence changed")
    if sha(sources["specialists"]) != panel["source_evidence"]["prior_jack_specialists"]["sha256"]:
        raise ValueError("Historical specialist evidence changed")
    routing = {"panel_sha256": sha(panel_file), "native_binary_sha256": EXPECTED_BINARY,
        "candidate_header_sha256": EXPECTED_HEADER, "chart_probe_source_sha256": sha(HERE / "recovery_probe.cpp"),
        "public_source_sha256": {k: sha(p) for k, p in sources.items()},
        "charts": panel["charts"], "rate": 1.0, "order": "1234567", "actual_fits": 0,
        "known_historical_panel": True, "native_catalog_mismatches_excluded": False,
        "prior_u_summary_sha256": sha(prior_work / "summary.json"),
        "recovery_build_provenance_sha256": sha(root / "recovery-build-provenance.json")}
    write_once(work / "input.json", routing)
    if (work / "summary.json").exists():
        saved = json.loads((work / "summary.json").read_text())
        if saved["input_routing_sha256"] != sha(work / "input.json"):
            raise ValueError("Completed native evaluation input changed")
        print(json.dumps({"completed_evaluation_reused": True, "new_native_calls": 0,
                          "summary_sha256": sha(work / "summary.json")}), flush=True)
        return
    rows, failures = {}, []
    started = time.monotonic()
    ledger_file = work / "native-attempts.jsonl"
    new_calls = 0
    with ledger_file.open("a", encoding="utf-8") as ledger:
        def evaluate(chart):
            md, path = chart["md5"], Path(chart["path"])
            raw = path.read_bytes()
            if hashlib.md5(raw).hexdigest() != md or hashlib.sha256(raw).hexdigest() != chart["sha256"]:
                raise ValueError("Original digest changed: " + md)
            dest = rawdir / (md + ".json")
            if dest.exists():
                result = json.loads(dest.read_text())
                cached = True
            else:
                proc = subprocess.run([str(binary), str(path)], capture_output=True, text=True, timeout=180)
                if proc.returncode:
                    raise RuntimeError("Native failure: " + proc.stderr[-2000:])
                lines = proc.stdout.splitlines()
                if len(lines) != 1:
                    raise ValueError("Expected exactly one original-rate result")
                result = json.loads(lines[0])
                cached = False
            if result["md5"] != md or result["order"] != "1234567" or result["rate"] != 1:
                raise ValueError("Native routing changed")
            if not finite(result) or len(result["s"]) != 8 or len(result["candidate"]) != 8:
                raise ValueError("Invalid native score shape or nonfinite output")
            if any(result["s"][j] != result["candidate"][j] for j in range(8) if j != 3):
                raise ValueError("Another axis changed")
            if result["gauge_unrounded_s"] != result["gauge_unrounded_candidate"] or result["lamps_s"] != result["lamps_candidate"]:
                raise ValueError("Gauge prediction changed")
            if result["fits_performed"] != 0 or result["gauge_action_max_abs_diff"] != 0:
                raise ValueError("Fit/gauge action contract changed")
            prior = json.loads((prior_work / "rows" / PRIOR_U_BINARY / (md + ".json")).read_text())
            for field in ("md5", "order", "rate", "heads", "total", "judge_rank", "s",
                          "jack_unrounded", "gauge_unrounded_s", "lamps_s", "hands_fourth"):
                if result[field] != prior[field]:
                    raise ValueError("Native S baseline changed versus the first 144-chart run: " + field)
            if not cached:
                write_once(dest, result)
            return md, result, cached

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {}
            for c in panel["charts"]:
                cache = rawdir / (c["md5"] + ".json")
                if not cache.exists():
                    ledger.write(json.dumps({"md5": c["md5"], "state": "submitted", "binary_sha256": EXPECTED_BINARY}) + "\n")
                    ledger.flush()
                    new_calls += 1
                futures[pool.submit(evaluate, c)] = c
            for done, future in enumerate(as_completed(futures), 1):
                c = futures[future]
                try:
                    md, result, cached = future.result()
                    rows[md] = result
                    ledger.write(json.dumps({"md5": md, "state": "cache_reused" if cached else "completed", "binary_sha256": EXPECTED_BINARY}) + "\n")
                except Exception as e:
                    failures.append({"md5": c["md5"], "error": str(e)})
                    ledger.write(json.dumps({"md5": c["md5"], "state": "failed", "binary_sha256": EXPECTED_BINARY, "error": str(e)}) + "\n")
                ledger.flush()
                if done % 12 == 0 or done == len(futures):
                    print(json.dumps({"completed": done, "total": len(futures), "failures": len(failures),
                                      "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)

    # All completed cases remain, even when fresh native S differs from the
    # old catalog. The archived and recomputed baselines are reported apart.
    catalog = {r[0]: tuple(Decimal(x) for x in r[1:9]) for r in table(sources["catalog"], False)}
    old_raw = {r["md5"]: Decimal(r["native_100_JACK"]) for r in table(sources["raw_s"])}
    baseline = {k: tuple(Decimal(str(x)) for x in r["s"]) for k, r in rows.items()}
    proposed = {k: tuple(Decimal(str(x)) for x in r["candidate"]) for k, r in rows.items()}
    primary = [r for r in table(sources["primary"]) if r["primary"] and r["md5"] in rows]
    specialist = [r["md5"] for r in table(sources["specialists"]) if r["md5"] in rows]
    helpers = module("jack_fixed_public_metrics", HERE / "catalog_unit.py")
    primary_groups = {"all_explicit_primary": primary,
        "single_jack_primary": [r for r in primary if r["primary"] == "JACK"],
        "any_jack_primary": [r for r in primary if "JACK" in r["primary"].split("+")],
        "joint_primary": [r for r in primary if "+" in r["primary"]]}
    discrepancy = {}
    for md, r in rows.items():
        delta = [baseline[md][i] - catalog[md][i] for i in range(8)]
        jack_delta = Decimal(str(r["jack_unrounded"])) - old_raw[md]
        if any(delta) or abs(jack_delta) > Decimal("1e-8"):
            discrepancy[md] = {"native_minus_catalog_axes": [str(x) for x in delta],
                "native_minus_archived_raw_jack": str(jack_delta),
                "kept_in_evaluation": True}
    native_deltas = [r["candidate_jack_unrounded"] - r["jack_unrounded"] for r in rows.values()]
    old_new = changes(rows, baseline, proposed)
    attempts = [json.loads(line) for line in ledger_file.read_text().splitlines()]
    summary = {"schema": "openlr2.jackcalibration.old_regression.recovery.v1",
        "actual_fits": 0, "evaluation_panel": "Known historical public 97-primary/47-JACK panel, not new human accuracy.",
        "native_binary_sha256": EXPECTED_BINARY, "candidate_header_sha256": EXPECTED_HEADER,
        "input_routing_sha256": sha(work / "input.json"), "regression_panel_sha256": sha(panel_file),
        "evaluator_source_sha256": sha(Path(__file__)), "rate": 1., "layout": "1234567",
        "requested_unique_originals": panel["requested_unique_charts"],
        "supported_originals": len(panel["charts"]), "completed_originals": len(rows),
        "failed_native_originals": len(failures), "acquisition_or_support_unavailable": len(panel["excluded_or_missing"]),
        "new_native_submissions_this_run": new_calls, "native_submissions_total": sum(r["state"] == "submitted" for r in attempts),
        "native_completed_calls_total": sum(r["state"] == "completed" for r in attempts),
        "native_cache_reuses_total": sum(r["state"] == "cache_reused" for r in attempts),
        "cohort_overlap_is_repeated_computation_not_new_sample": True,
        "candidate_changes": old_new, "unrounded_jack_change": spread(native_deltas),
        "candidate_unrounded_increases_gt_1e_minus8": sum(x > 1e-8 for x in native_deltas),
        "catalog_comparison": {"charts_with_any_display_axis_mismatch": sum(any(baseline[k][i] != catalog[k][i] for i in range(8)) for k in rows),
            "display_jack_mismatches": sum(baseline[k][3] != catalog[k][3] for k in rows),
            "max_absolute_display_axis_difference": float(max((abs(baseline[k][i] - catalog[k][i]) for k in rows for i in range(8)), default=Decimal(0))),
            "max_absolute_raw_jack_difference": max((abs(rows[k]["jack_unrounded"] - float(old_raw[k])) for k in rows), default=0.),
            "mismatch_exclusions": 0,
            "per_chart_details_private": True},
        "primary": {name: {tag: helpers.primary_metrics(group, pred) for tag, pred in
            (("archived_catalog_S", catalog), ("fresh_native_S", baseline), ("candidate", proposed))}
            for name, group in primary_groups.items()},
        "jack_specialist47": {"requested": 47, **{tag: helpers.specialists_metrics(specialist, pred) for tag, pred in
            (("archived_catalog_S", catalog), ("fresh_native_S", baseline), ("candidate", proposed))}},
        "preservation": {"other_seven_axes_changed": 0, "unrounded_gauge_changed": 0,
                         "rounded_lamps_changed": 0, "gauge_actions_changed": 0},
        "prior_native_s_comparison": {"previous_panel": "Same 144 originals in the rejected U evaluation",
            "compared_completed_originals": len(rows), "exact_s_baseline_mismatches": 0,
            "compared_fields": ["s", "jack_unrounded", "gauge_unrounded_s", "lamps_s", "heads", "total", "judge_rank", "hands_fourth"],
            "previous_binary_sha256": PRIOR_U_BINARY},
        "limitations": ["This is a previously used regression panel; evidence is not a fresh holdout.",
            "Missing/unsupported originals are listed privately and not replaced or counted as evaluated.",
            "Archived S and fresh native S are separate baselines; disagreement never excludes a completed original.",
            "One original layout/rate is evaluated here; six-layout/speed controls are a separate repeated-measurement audit.",
            "Source-table registration and historical named axes do not provide human JACK absolute scores.",
            "No candidate parameter is tuned by this evaluation."]}
    write_once(work / "failures.json", failures)
    write_once(work / "catalog-discrepancies-private.json", discrepancy)
    write_once(work / "summary.json", summary)
    print(json.dumps({k: summary[k] for k in ("completed_originals", "failed_native_originals", "catalog_comparison", "primary", "jack_specialist47")}, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_root", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 4:
        raise SystemExit("Use between one and four native workers")
    run(args.private_root, args.workers)
