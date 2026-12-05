"""Audit the native S JACK path for every available original, without fitting.

The per-chart diagnostic and source routing remain in the private output.
Only anonymous grouped summaries are suitable for the public repository.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import time


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def inputs(root):
    note_manifest = root / "notesroles-20261205/manifest.json"
    strategy_manifest = root / "strategy-20261205/cohort.json"
    charts = {}
    for c in json.loads(note_manifest.read_text())["charts"]:
        charts[c["md5"]] = {k: c[k] for k in ("md5", "sha256", "path", "family", "tables")}
    for c in json.loads(strategy_manifest.read_text())["charts"]:
        if c["md5"] in charts:
            continue
        path = root / "strategy-20261205/charts" / (c["md5"] + ".bms")
        if not path.exists():
            raise FileNotFoundError(path)
        level = int(c["level"])
        band = ("extreme" if c["table"] == "overjoy" else
                "low" if level <= 8 else "middle" if level <= 16 else "high")
        charts[c["md5"]] = {"md5": c["md5"], "sha256": c["sha256"], "path": str(path),
                              "family": None, "tables": [{"name": c["table"], "level": level, "band": band}]}
    return sorted(charts.values(), key=lambda c: c["md5"]), {
        "notes_manifest_sha256": sha(note_manifest), "strategy_manifest_sha256": sha(strategy_manifest)}


def distribution(values):
    values = sorted(values)
    if not values:
        return {"count": 0}
    def quantile(p):
        index = (len(values) - 1) * p
        lower = int(index)
        return values[lower] + (values[min(lower + 1, len(values) - 1)] - values[lower]) * (index - lower)
    return {"count": len(values), "minimum": values[0], "p10": quantile(.1),
            "median": statistics.median(values), "mean": statistics.mean(values),
            "p90": quantile(.9), "p99": quantile(.99), "maximum": values[-1]}


def summarize(rows):
    out = {"charts": len(rows), "jack_before_round": distribution([r["jack_before_display_round"] for r in rows])}
    for moment in ("at_actual_clock", "largest_ungated_sample"):
        observed = [r[moment] for r in rows if r[moment]]
        branches = {"fit": 0, "intensity": 0, "repeat": 0}
        for r in observed:
            branches[("fit", "intensity", "repeat")[int(r["selected_branch"])]] += 1
        out[moment] = {"selected_branch_counts": branches,
                       "measurements": {k: distribution([r[k] for r in observed]) for k in
                           ("motor", "pressure", "relative_pressure_factor", "shared_pressure_gain",
                            "core", "stop_evidence", "stop_additive", "intensity", "repeat", "native_effort")},
                       "stop_additive_share_of_fit": distribution([r["stop_additive"] / r["fit"]
                                                                  if r["fit"] else 0. for r in observed])}
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private_root", type=Path)
    p.add_argument("native_path", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    charts, provenance = inputs(args.private_root.resolve())
    tool = args.native_path.resolve()
    binary = sha(tool)
    base = args.output.resolve()
    routing = {"charts": charts, "provenance": provenance, "binary_sha256": binary,
               "source_sha256": sha(Path(__file__)), "score_used_for_selection": False,
               "fits_performed": 0}
    write(base / "input.json", routing)
    raw = base / "rows" / binary
    raw.mkdir(parents=True, exist_ok=True)
    def run(c):
        path = Path(c["path"])
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != c["sha256"] or hashlib.md5(data).hexdigest() != c["md5"]:
            raise ValueError("Original input checksum mismatch: " + c["md5"])
        dest = raw / (c["md5"] + ".json")
        if dest.exists():
            result = json.loads(dest.read_text())
        else:
            proc = subprocess.run([str(tool), str(path)], text=True, capture_output=True, timeout=120)
            if proc.returncode:
                raise RuntimeError(c["md5"] + ": " + proc.stderr[-2000:])
            result = json.loads(proc.stdout)
            if result["case"] != c["md5"]:
                raise ValueError("Native output did not identify the selected chart")
            write(dest, result)
        return c, result
    complete, failures = [], []
    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run, c): c for c in charts}
        for i, future in enumerate(as_completed(futures), 1):
            try:
                complete.append(future.result())
            except Exception as e:
                failures.append({"md5": futures[future]["md5"], "error": str(e)})
            if i % 50 == 0 or i == len(charts):
                print(json.dumps({"completed": i, "total": len(charts), "failures": len(failures),
                                  "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)
    write(base / "failures.json", failures)
    groups = {("all", "all"): [r for _, r in complete]}
    for c, r in complete:
        membership = {(m["name"], m["band"]) for m in c["tables"]}
        for key in membership:
            groups.setdefault(key, []).append(r)
    result = {"schema": "native-s-jack-audit-1", "selected_originals": len(charts),
              "completed_originals": len(complete), "failed_originals": len(failures),
              "native_binary_sha256": binary, "input_routing_sha256": sha(base / "input.json"),
              "source_sha256": sha(Path(__file__)), "input_provenance": provenance,
              "fits_performed": 0, "product_changed": False,
              "limitations": ["These are native computational diagnostics, not human error measurements.",
                              "The largest sampled effort is a diagnostic of the positive tempo integral, not a replacement final score.",
                              "The 863-chart base was selected for NOTES/DELAY source coverage, not JACK prevalence.",
                              "Table memberships overlap; group counts are not additional independent originals.",
                              "No family count is inferred for the additional strategy originals."],
              "groups": [{"table": table, "band": band, **summarize(rows)}
                         for (table, band), rows in sorted(groups.items())]}
    write(base / "summary.json", result)
    print(json.dumps({k: result[k] for k in ("selected_originals", "completed_originals", "failed_originals", "fits_performed")}), flush=True)


if __name__ == "__main__":
    main()
