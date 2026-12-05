"""Compare the frozen pressure candidate over originals and layout/rate repeats.

    python -B v53/jackcalibration/run_comparison.py PRIVATE_ROOT BINARY OUTPUT \
        --build-provenance PRIVATE/chart-build-provenance.json \
        --native-root /path/to/OpenLR2-S --public-results v53/jackcalibration/results

The 873 prior originals and 17 newly verified originals form the 890-chart
whole-corpus comparison. The independently source-selected 29-chart panel has
six layouts at .98/1/1.02: 522 repeated conditions, not 522 independent songs.
Originals, cached individual outputs, source labels, and routing stay private.
This runner never fits parameters and never changes product code.
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import time

from audit_corpus import distribution, inputs, sha, write

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
AXES = ["NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN"]
LAYOUTS = ["1234567", "7654321", "1357246", "6427531", "1324657", "7564231"]
RATES = [.98, 1., 1.02]
JACK = 3
LIMITATIONS = [
    "These are computational candidate comparisons, not new human difficulty or error measurements.",
    "A pressure attribution rule and its native return predicates do not establish human JACK accuracy.",
    "The original corpus was collected mainly for NOTES/DELAY source coverage, not JACK population prevalence.",
    "Specialist registration and explicit source clauses are positive context/presence evidence, never exhaustive primary-axis or absolute-score truth.",
    "Micro-jack registration does not imply exactly two/three hits or absence of sustained four-plus returns.",
    "Source-relative low bands do not certify player HARD/recommendation 1-3 coverage.",
    "Table membership overlaps; layout/rate repetitions and two device observations are not independent songs.",
    "Original historical train/test splits are unavailable; current family separation is not proof of historical non-exposure.",
    "The rejected uniform 0.97 JACK candidate is separate; it is neither applied nor refitted here.",
]


def load(path):
    return json.loads(Path(path).read_bytes())


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def rank(values):
    """Descending competition with ties assigned their mean rank, starting at 1."""
    order = sorted(range(len(values)), key=lambda i: -values[i])
    result = [0.] * len(values)
    start = 0
    while start < len(order):
        stop = start + 1
        while stop < len(order) and values[order[stop]] == values[order[start]]:
            stop += 1
        value = (start + 1 + stop) / 2
        for i in order[start:stop]:
            result[i] = value
        start = stop
    return result


def correlation(a, b):
    if len(a) < 2:
        return None
    ma, mb = statistics.mean(a), statistics.mean(b)
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((x - mb) ** 2 for x in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb) if va and vb else None


def chart_ordering(rows):
    old = [r["jack_unrounded"] for r in rows]
    new = [r["candidate_jack_unrounded"] for r in rows]
    ro, rn = rank(old), rank(new)
    discordant = untied = introduced_ties = removed_ties = 0
    for i in range(len(rows)):
        for j in range(i):
            a, b = old[i] - old[j], new[i] - new[j]
            if a and b:
                untied += 1
                discordant += (a < 0) != (b < 0)
            introduced_ties += bool(a) and not b
            removed_ties += not a and bool(b)
    return {"spearman_with_average_ties": correlation(ro, rn),
        "absolute_rank_change": distribution([abs(a - b) for a, b in zip(ro, rn)]),
        "pairs_untied_in_both": untied, "discordant_pairs": discordant,
        "discordant_fraction_of_untied_pairs": discordant / untied if untied else None,
        "new_tied_pairs": introduced_ties, "previously_tied_pairs_separated": removed_ties}


def score_summary(rows):
    old = [r["jack_unrounded"] for r in rows]
    new = [r["candidate_jack_unrounded"] for r in rows]
    delta = [b - a for a, b in zip(old, new)]
    relative = [(b / a - 1.) * 100. for a, b in zip(old, new) if a > 0.]
    old_rank = [rank(r["s"])[JACK] for r in rows]
    new_rank = [rank(r["candidate"])[JACK] for r in rows]
    top_old = [r["s"][JACK] == max(r["s"]) for r in rows]
    top_new = [r["candidate"][JACK] == max(r["candidate"]) for r in rows]
    return {"conditions": len(rows), "jack_unrounded_s": distribution(old),
        "jack_unrounded_candidate": distribution(new),
        "jack_candidate_minus_s": distribution(delta),
        "jack_relative_change_percent_baseline_positive": distribution(relative),
        "baseline_zero": sum(a == 0. for a in old),
        "baseline_zero_candidate_positive": sum(a == 0. and b > 0. for a, b in zip(old, new)),
        "strictly_decreased": sum(d < 0. for d in delta),
        "exactly_unchanged": sum(d == 0. for d in delta),
        "strictly_increased": sum(d > 0. for d in delta),
        "displayed_jack_change": distribution([r["candidate"][JACK] - r["s"][JACK] for r in rows]),
        "within_chart_axis_rank": {"s": distribution(old_rank), "candidate": distribution(new_rank),
            "candidate_minus_s_rank": distribution([b - a for a, b in zip(old_rank, new_rank)]),
            "top_tied_or_sole_s": sum(top_old), "top_tied_or_sole_candidate": sum(top_new),
            "top_status_lost": sum(a and not b for a, b in zip(top_old, top_new)),
            "top_status_gained": sum(b and not a for a, b in zip(top_old, top_new)),
            "is_accuracy_measure": False},
        "between_chart_unrounded_jack_ordering": chart_ordering(rows)}


def invariants(rows):
    return {"conditions_checked": len(rows), "axis_order": AXES,
        "non_jack_axis_changes": {axis: sum(r["s"][i] != r["candidate"][i] for r in rows)
                                  for i, axis in enumerate(AXES) if i != JACK},
        "non_jack_axis_max_abs_difference": max((r["other_axis_max_abs_diff"] for r in rows), default=0.),
        "gauge_neutral_action_max_abs_difference": max((r["gauge_action_max_abs_diff"] for r in rows), default=0.),
        "unrounded_gauge_changed_conditions": sum(r["gauge_unrounded_s"] != r["gauge_unrounded_candidate"] for r in rows),
        "rounded_easy_hard_changed_conditions": sum(r["lamps_s"] != r["lamps_candidate"] for r in rows)}


def physical_summary(rows):
    scopes = [r["scope"] for r in rows]
    keys = sorted(set.intersection(*(set(s) for s in scopes))) if scopes else []
    out = {"conditions": len(rows), "heads": distribution([r["heads"] for r in rows]),
        "total": distribution([r["total"] for r in rows]),
        "scope": {key: distribution([s[key] for s in scopes]) for key in keys},
        "selected_keyboard_row_fraction": distribution([s["selected_rows"] / s["observed_rows"]
             if s["observed_rows"] else 0. for s in scopes]),
        "scope_domain": "One observation at the actual transformed chart clock, not aggregate coverage of every tempo-integral sample. Counter meanings are defined by the compiled candidate source.",
        "scope_is_independent_four_plus_ground_truth": False,
        "hands_fourth": {}}
    for device in ("keyboard", "beat_controller"):
        channels = sorted(set.intersection(*(set(r["hands_fourth"][device]) for r in rows))) if rows else []
        out["hands_fourth"][device] = {key: distribution([r["hands_fourth"][device][key] for r in rows]) for key in channels}
    return out


def verify_build(args):
    build = load(args.build_provenance)
    binary = sha(args.binary)
    if binary != build["binary_sha256"]:
        raise ValueError("Native binary differs from frozen build provenance")
    dependencies = build["native_inputs"]
    probe = Path(build["source"])
    if not probe.is_absolute():
        probe = REPO / probe
    probe = probe.resolve()
    probe_entry = "repository/" + str(probe.relative_to(REPO))
    if probe_entry not in dependencies:
        raise ValueError("Build provenance lacks its declared probe source")
    headers = {name: value for name, value in dependencies.items()
               if name.startswith("repository/v53/jackcalibration/") and name.endswith(".hpp")}
    if not headers:
        raise ValueError("Build provenance lacks a candidate header")
    for name, expected in dependencies.items():
        if name.startswith("repository/"):
            path = REPO / name[len("repository/"):]
        elif name.startswith("native/"):
            path = args.native_root / name[len("native/"):]
        else:
            raise ValueError("Unrecognized dependency routing: " + name)
        if sha(path) != expected:
            raise ValueError("Native source differs from frozen build: " + name)
    return {"binary_sha256": binary, "build_provenance_sha256": sha(args.build_provenance),
        "source_dependency_count": len(dependencies), "source_dependencies_sha256": digest(dependencies),
        "probe_source": probe_entry, "probe_sha256": dependencies[probe_entry],
        "candidate_headers": headers,
        "candidate_header_sha256": next(iter(headers.values())) if len(headers) == 1 else None,
        "runner_sha256": sha(__file__)}


def chart_inputs(private):
    base, prior = inputs(private)
    panel_path = private / "jackcalibration-20261205/panel.json"
    panel = load(panel_path)
    combined = {r["md5"]: r for r in base}
    matrix = []
    for c in panel["charts"]:
        r = {key: c[key] for key in ("md5", "sha256", "path", "family", "tables", "new_original",
             "selection_slot", "selection_reason", "family_uncertainty")}
        if c["md5"] in combined and combined[c["md5"]]["sha256"] != c["sha256"]:
            raise ValueError("Panel and corpus original checksums disagree")
        combined[c["md5"]] = r
        matrix.append(r)
    if len(base) != 873 or len(combined) != 890 or len(matrix) != 29:
        raise ValueError("The preregistered 873 + 17 / 29 panel population changed")
    if len({c["family"] for c in matrix}) != len(matrix):
        raise ValueError("Panel family duplicated")
    # Apply the same four frozen difficulty snapshots to every selected MD5.
    # The older corpus manifest recorded three-table coverage, whereas the new
    # panel recorded Overjoy intersections too. Mixing those metadata sources
    # would undercount Overjoy membership without changing any score.
    checksums = load(private / "jackcalibration-20261205/collection-summary.json")["source_checksums"]
    memberships = defaultdict(list)
    table_hashes = {}
    for table in ("insane", "satellite", "stella", "overjoy"):
        path = private / "jackcalibration-20261205/sources" / (table + ".json")
        table_hashes[table] = sha(path)
        if table_hashes[table] != checksums[table]:
            raise ValueError("Grouping table differs from frozen collection snapshot")
        for row in load(path):
            md = str(row.get("md5") or "").strip().lower()
            if md not in combined:
                continue
            level = str(row.get("level", ""))
            try:
                number = int(level)
                if table == "overjoy":
                    band = "extreme" if 0 <= number <= 8 else "ungraded"
                elif table == "insane":
                    band = "low" if 1 <= number <= 8 else "middle" if 9 <= number <= 16 else "high" if 17 <= number <= 25 else "ungraded"
                else:
                    band = "low" if 0 <= number <= 4 else "middle" if 5 <= number <= 8 else "high" if 9 <= number <= 12 else "ungraded"
            except ValueError:
                band = "ungraded"
            member = {"name": table, "level": level, "band": band}
            if member not in memberships[md]:
                memberships[md].append(member)
    for md, row in combined.items():
        row["tables"] = sorted(memberships[md], key=lambda m: (m["name"], m["level"]))
    source = load(private / "notesroles-20261205/manifest.json")
    conditional = sum("conditional_source" in c.get("raw_metadata", {}).get("format_flags", []) for c in source["charts"])
    return sorted(combined.values(), key=lambda c: c["md5"]), sorted(matrix, key=lambda c: c["md5"]), {
        **prior, "panel_sha256": sha(panel_path), "grouping_table_sha256": table_hashes,
        "grouping_rule": "Uniform exact-MD5 join to all four frozen difficulty snapshots for every original; no role labels or score selection.",
        "conditional_prior_originals_at_fixed_seed_zero": conditional,
        "panel_unresolved_family_charts": sum(bool(c["family_uncertainty"]) for c in matrix)}


def validate(rows, chart, mode):
    wanted = {(order, rate) for order in LAYOUTS for rate in RATES} if mode == "matrix" else {("1234567", 1.)}
    if len(rows) != len(wanted) or {(r["order"], r["rate"]) for r in rows} != wanted:
        raise ValueError("Native condition count/layout/rate contract mismatch")
    for r in rows:
        if r["md5"] != chart["md5"] or r["fits_performed"] != 0:
            raise ValueError("Native chart identity or fit count mismatch")
        if len(r["s"]) != 8 or len(r["candidate"]) != 8:
            raise ValueError("Native score axis count mismatch")
        def finite(value):
            if isinstance(value, (int, float)) and not math.isfinite(value):
                raise ValueError("Nonfinite native measurement")
            if isinstance(value, list):
                for x in value: finite(x)
            if isinstance(value, dict):
                for x in value.values(): finite(x)
        finite(r)
        if any(r["s"][i] != r["candidate"][i] for i in range(8) if i != JACK) or \
           r["other_axis_max_abs_diff"] != 0. or r["gauge_action_max_abs_diff"] != 0. or \
           r["gauge_unrounded_s"] != r["gauge_unrounded_candidate"] or r["lamps_s"] != r["lamps_candidate"]:
            raise ValueError("Non-JACK axis or rounded/unrounded gauge changed")
        if r["heads"] <= 0 or r["scope"]["selected_rows"] > r["scope"]["observed_rows"]:
            raise ValueError("Invalid native physical counts")
    if len({(r["heads"], r["total"], r["judge_rank"]) for r in rows}) != 1:
        raise ValueError("Layout/rate transformation changed heads/TOTAL/judge rank")


def run_stage(charts, mode, args, build, tool):
    folder = args.output / "cache" / build["binary_sha256"] / mode
    folder.mkdir(parents=True, exist_ok=True)
    def run(chart):
        path = Path(chart["path"])
        raw = path.read_bytes()
        if hashlib.md5(raw).hexdigest() != chart["md5"] or hashlib.sha256(raw).hexdigest() != chart["sha256"]:
            raise ValueError("Original MD5/SHA-256 mismatch")
        target = folder / (chart["md5"] + ".jsonl")
        meta_path = target.with_suffix(".meta.json")
        cached = target.exists() and meta_path.exists()
        if cached:
            meta = load(meta_path)
            if meta["output_sha256"] != sha(target) or meta["original_sha256"] != chart["sha256"] or meta["binary_sha256"] != build["binary_sha256"]:
                raise ValueError("Native cache provenance mismatch")
            output = target.read_text()
        else:
            if args.cache_only:
                raise RuntimeError("Cache-only aggregation lacks a verified native output")
            flags = ["--matrix"] if mode == "matrix" else []
            process = subprocess.run([str(tool), *flags, str(path)], text=True, capture_output=True,
                                     timeout=600 if mode == "matrix" else 180)
            if process.returncode:
                raise RuntimeError("Native process failed: " + process.stderr[-2000:])
            output = process.stdout
        rows = [json.loads(line) for line in output.splitlines() if line.strip()]
        validate(rows, chart, mode)
        if not cached:
            temp = target.with_suffix(".tmp")
            temp.write_text(output)
            temp.replace(target)
            write(meta_path, {"output_sha256": sha(target), "original_sha256": chart["sha256"],
                "binary_sha256": build["binary_sha256"], "conditions": len(rows), "mode": mode})
        return chart, rows, {"md5": chart["md5"], "cache_sha256": sha(target), "conditions": len(rows), "reused": cached}
    complete, failures, ledger = {}, [], []
    reported_condition_block = 0
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run, chart): chart for chart in charts}
        for i, future in enumerate(as_completed(futures), 1):
            chart = futures[future]
            try:
                _, rows, entry = future.result()
                complete[chart["md5"]] = rows
                ledger.append(entry)
            except Exception as e:
                failures.append({"md5": chart["md5"], "error": str(e)})
                print(json.dumps({"stage": mode, "failure": str(e), "failed_count": len(failures)}), flush=True)
            condition_count = sum(entry["conditions"] for entry in ledger)
            condition_block = condition_count // 50
            if i % 50 == 0 or i == len(charts) or (mode == "matrix" and condition_block > reported_condition_block):
                print(json.dumps({"stage": mode, "completed_originals": i, "total_originals": len(charts),
                    "completed_conditions": condition_count, "failures": len(failures),
                    "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)
                reported_condition_block = condition_block
    write(args.output / (mode + "-failures.json"), failures)
    write(args.output / (mode + "-cache-ledger.json"), sorted(ledger, key=lambda r: r["md5"]))
    return complete, failures


def base_report(kind, provenance, build, args):
    notes = LIMITATIONS + ([
        "This pressure candidate retains the <0.38-second return support predicate; it does not guarantee preservation of every slower four-plus run with accompaniment.",
        "The existing global independent-return gate remains a separate semantic limitation."] if args.candidate_name == "pressure" else [])
    return {"schema": "openlr2.jackcalibration." + args.candidate_name + "_" + kind + ".v1",
        "candidate_name": args.candidate_name, "build": build,
        "input_provenance": provenance, "fits_performed": 0, "score_used_for_selection": False,
        "runner_modifies_product": False, "axis_order": AXES, "workers": args.workers,
        "limitations": notes,
        "conditional_source_policy": "Full corpus retains existing conditional sources at decoder seed 0; matrix panel excludes conditional sources. Other random branches are not certified."}


def corpus_report(charts, complete, failures, provenance, build, args):
    groups = defaultdict(list)
    rows = []
    new = []
    for chart in charts:
        if chart["md5"] not in complete:
            continue
        r, = complete[chart["md5"]]
        rows.append(r)
        for key in {(m["name"], str(m["band"])) for m in chart["tables"]}:
            groups[key].append(r)
        if chart.get("new_original"):
            new.append(r)
    return {**base_report("corpus", provenance, build, args), "expected_originals": len(charts),
        "completed_originals": len(complete), "failed_originals": len(failures),
        "all_expected_completed": len(complete) == len(charts), "actual_rates": [1.], "actual_layouts": ["1234567"],
        "input_routing_sha256": sha(args.output / "input.json"),
        "cache_ledger_sha256": sha(args.output / "corpus-cache-ledger.json"),
        "invariants": invariants(rows), "all": score_summary(rows),
        "table_band_groups": [{"table": table, "band": band, **score_summary(values)}
                              for (table, band), values in sorted(groups.items())],
        "new_original_physical_evidence_only": physical_summary(new),
        "new_originals": len(new), "source_registration_is_accuracy_target": False,
        "originals_with_no_four_table_membership": sum(not c["tables"] for c in charts),
        "execution": execution_summary(args.output / "corpus-cache-ledger.json")}


def execution_summary(path):
    rows = load(path)
    return {"native_processes_started_in_this_invocation": sum(not r["reused"] for r in rows),
        "native_conditions_computed_in_this_invocation": sum(r["conditions"] for r in rows if not r["reused"]),
        "cached_process_outputs_revalidated": sum(r["reused"] for r in rows),
        "cached_conditions_revalidated": sum(r["conditions"] for r in rows if r["reused"])}


def matrix_report(charts, complete, failures, corpus, provenance, build, args):
    rows = [r for c in charts for r in complete.get(c["md5"], [])]
    paired = []
    identity_mismatches = []
    for chart in charts:
        matrix = complete.get(chart["md5"], [])
        by = {(r["order"], r["rate"]): r for r in matrix}
        if matrix and chart["md5"] in corpus and by[("1234567", 1.)] != corpus[chart["md5"]][0]:
            identity_mismatches.append(chart["md5"])
        for order in LAYOUTS:
            for low, high in zip(RATES, RATES[1:]):
                if (order, low) not in by or (order, high) not in by:
                    continue
                a, b = by[(order, low)], by[(order, high)]
                paired.append({"md5": chart["md5"], "order": order, "low": low, "high": high,
                    "s_unrounded_delta": b["jack_unrounded"] - a["jack_unrounded"],
                    "candidate_unrounded_delta": b["candidate_jack_unrounded"] - a["candidate_jack_unrounded"],
                    "s_display_delta": b["s"][JACK] - a["s"][JACK],
                    "candidate_display_delta": b["candidate"][JACK] - a["candidate"][JACK]})
    write(args.output / "matrix-speed-pairs.json", paired)
    write(args.output / "matrix-identity-mismatches.json", identity_mismatches)
    speed = {}
    for kind in ("unrounded", "display"):
        before = [r["s_" + kind + "_delta"] for r in paired]
        after = [r["candidate_" + kind + "_delta"] for r in paired]
        speed[kind] = {"comparisons": len(paired), "s_strict_decreases": sum(v < 0. for v in before),
            "candidate_strict_decreases": sum(v < 0. for v in after),
            "new_strict_decreases": sum(a >= 0. and b < 0. for a, b in zip(before, after)),
            "resolved_strict_decreases": sum(a < 0. and b >= 0. for a, b in zip(before, after)),
            "s_decreases_beyond_1e_9": sum(v < -1.e-9 for v in before),
            "candidate_decreases_beyond_1e_9": sum(v < -1.e-9 for v in after),
            "s_increase_distribution": distribution(before), "candidate_increase_distribution": distribution(after)}
    layout_range = {"s": [], "candidate": []}
    for chart in charts:
        identity = [r for r in complete.get(chart["md5"], []) if r["rate"] == 1.]
        if len(identity) == len(LAYOUTS):
            for name, key in (("s", "jack_unrounded"), ("candidate", "candidate_jack_unrounded")):
                layout_range[name].append(max(r[key] for r in identity) - min(r[key] for r in identity))
    by_condition = []
    for order in LAYOUTS:
        for rate in RATES:
            subset = [r for r in rows if r["order"] == order and r["rate"] == rate]
            by_condition.append({"layout": order, "rate": rate, **score_summary(subset)})
    return {**base_report("matrix", provenance, build, args),
        "expected_originals": len(charts), "completed_originals": len(complete), "failed_originals": len(failures),
        "expected_conditions": len(charts) * len(LAYOUTS) * len(RATES), "completed_conditions": len(rows),
        "all_expected_completed": len(complete) == len(charts), "actual_rates": RATES, "actual_layouts": LAYOUTS,
        "rate_note": "The collection manifest's .8/1/1.2 values were an unexecuted proposal; this run executes .98/1/1.02 only.",
        "transform_note": "Decoded onsets, hold ends, BPM/STOP clock are divided by rate; key lanes are permuted, scratch side and TOTAL/rank/heads retained. This is not whole-hand reflection.",
        "invariants": invariants(rows), "identity_corpus_mismatch_originals": len(identity_mismatches),
        "speed_monotonicity": speed, "six_layout_jack_range_at_rate_one": {k: distribution(v) for k, v in layout_range.items()},
        "by_layout_rate": by_condition, "cache_ledger_sha256": sha(args.output / "matrix-cache-ledger.json"),
        "speed_pairs_sha256": sha(args.output / "matrix-speed-pairs.json"),
        "execution": execution_summary(args.output / "matrix-cache-ledger.json")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_root", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--build-provenance", type=Path, required=True)
    parser.add_argument("--native-root", type=Path, required=True)
    parser.add_argument("--public-results", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--candidate-name", choices=("pressure", "recovery"), default="pressure",
                        help="Artifact name/interpretation only; does not change native values")
    parser.add_argument("--cache-only", action="store_true", help="Reaggregate verified caches without native execution")
    args = parser.parse_args()
    for name in ("private_root", "binary", "output", "build_provenance", "native_root"):
        setattr(args, name, getattr(args, name).resolve())
    if args.workers < 1 or args.workers > 4:
        raise ValueError("Use one to four workers")
    args.output.mkdir(parents=True, exist_ok=True)
    # One lock for this entire current corpus, even if a second caller chooses
    # another output directory. OS releases it on exit; no stale-lock guessing.
    with (args.private_root / "jackcalibration-20261205/comparison.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("A pressure corpus comparison is already running")
        build = verify_build(args)
        charts, matrix, provenance = chart_inputs(args.private_root)
        write(args.output / "input.json", {"charts": charts, "matrix": matrix, "provenance": provenance,
            "build": build, "rates": RATES, "layouts": LAYOUTS, "fits_performed": 0})
        # Execute an immutable binary snapshot, protecting a running audit from
        # accidental replacement of the source build's output file.
        tool = args.output / "tools" / build["binary_sha256"]
        tool.parent.mkdir(parents=True, exist_ok=True)
        if not tool.exists():
            tool.write_bytes(args.binary.read_bytes())
            tool.chmod(0o700)
        if sha(tool) != build["binary_sha256"]:
            raise ValueError("Immutable binary snapshot changed")
        print(json.dumps({"stage": "start", "binary_sha256": build["binary_sha256"],
            "corpus_originals": len(charts), "matrix_originals": len(matrix), "matrix_conditions": len(matrix) * 18}), flush=True)
        full, fail_full = run_stage(charts, "corpus", args, build, tool)
        report_full = corpus_report(charts, full, fail_full, provenance, build, args)
        write(args.output / (args.candidate_name + "-corpus.json"), report_full)
        print(json.dumps({"stage": "corpus_summary", "invariants": report_full["invariants"],
            "jack_change": report_full["all"]["jack_candidate_minus_s"]}), flush=True)
        repeated, fail_matrix = run_stage(matrix, "matrix", args, build, tool)
        report_matrix = matrix_report(matrix, repeated, fail_matrix, full, provenance, build, args)
        if verify_build(args) != build or sha(tool) != build["binary_sha256"]:
            raise ValueError("Frozen native build changed during comparison")
        write(args.output / (args.candidate_name + "-matrix.json"), report_matrix)
        if args.public_results:
            # These objects contain aggregate measurements and hashes only.
            write(args.public_results / (args.candidate_name + "-corpus.json"), report_full)
            write(args.public_results / (args.candidate_name + "-matrix.json"), report_matrix)
            summary = load(args.private_root / "jackcalibration-20261205/collection-summary.json")
            audit_path = args.private_root / "jackcalibration-20261205/source-reader-audit.json"
            audit = load(audit_path)
            summary["original_clock_support_audit"] = {k: audit[k] for k in
                ("panel_sha256", "source_reader_sha256", "passed", "total", "fit_count", "score_or_prediction_read")}
            summary["original_clock_audit_sha256"] = sha(audit_path)
            summary["actual_comparison_rates"] = RATES
            summary["actual_comparison_layouts"] = LAYOUTS
            write(args.public_results / "collection-summary.json", summary)
        print(json.dumps({"stage": "complete", "corpus": len(full), "matrix_conditions": report_matrix["completed_conditions"],
            "failures": len(fail_full) + len(fail_matrix), "identity_mismatches": report_matrix["identity_corpus_mismatch_originals"],
            "speed": report_matrix["speed_monotonicity"], "fits_performed": 0}), flush=True)
        if fail_full or fail_matrix or report_matrix["identity_corpus_mismatch_originals"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
