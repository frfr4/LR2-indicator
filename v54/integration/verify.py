"""Compare installed runtime gauge inputs and exercise cache/TSV migration.

Outputs with chart identifiers stay in a caller-supplied directory outside the
repository. This performs Linux diagnostic builds only; it never installs a
model, generates a product catalog, or starts a Windows/game build.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess

from build import build, sha, REPO

AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
GAUGE_FIELDS = (
    "gauge_valid", "gauge_flags", "gauge_actions", "gauge_basis_easy", "gauge_basis_hard",
    "gauge_cost_easy", "gauge_cost_hard", "gauge_encoded_easy", "gauge_encoded_hard",
    "gauge_path", "gauge_unrounded", "lamps",
)


def write(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def finite(value) -> bool:
    if isinstance(value, dict):
        return all(finite(x) for x in value.values())
    if isinstance(value, list):
        return all(finite(x) for x in value)
    return not isinstance(value, float) or math.isfinite(value)


def synthetic(folder: Path) -> dict[str, Path]:
    folder.mkdir(parents=True, exist_ok=True)
    patterns = {
        "stream": ([1, 2, 4, 8, 16, 32, 64] * 19)[:128],
        "jumpstream": [1, 6, 8, 48, 64, 3, 16, 96] * 16,
        "handstream": [7, 8, 112, 1, 14, 16, 97, 4] * 16,
        "jack": [1] * 128,
        "mixed_chordjack": [3, 3, 12, 12, 48, 48, 65, 65] * 16,
        "separated_handstream_jack": [7, 8, 112, 1] * 16 + [0] * 192 + [1] * 64,
        "unreachable_easy": [1, 6, 8, 48, 64, 3, 16, 96] * 16,
    }
    files = {}
    for name, masks in patterns.items():
        total = 20 if name == "unreachable_easy" else 300
        lines = ["#PLAYER 1", "#TITLE v54 integration " + name, "#BPM 180", "#RANK 2",
                 "#TOTAL " + str(total), "#WAV01 integration.wav"]
        for start in range(0, len(masks), 16):
            group = masks[start:start + 16]
            for lane, channel in enumerate(("11", "12", "13", "14", "15", "18", "19")):
                if not any(mask & (1 << lane) for mask in group):
                    continue
                line = "".join("01" if mask & (1 << lane) else "00" for mask in group)
                lines.append(f"#{start // 16 + 1:03d}{channel}:{line}")
        content = ("\n".join(lines) + "\n").encode()
        md5 = hashlib.md5(content).hexdigest()
        path = folder / (md5 + ".bms")
        path.write_bytes(content)
        files[name] = path
    return files


def check_build(native: Path, output: Path, tool: str) -> dict:
    evidence = json.loads((output / (tool + "-build.json")).read_text())
    if sha(output / tool) != evidence["binary_sha256"]:
        raise ValueError("Compiled integration binary changed")
    for name, digest in evidence["inputs"].items():
        prefix, relative = name.split("/", 1)
        path = (native if prefix == "native" else REPO) / relative
        if sha(path) != digest:
            raise ValueError("Compiled integration source changed: " + name)
    return evidence


def probe(binary: Path, files: list[Path], destination: Path) -> dict:
    # A -> other chart(s) -> A catches cross-chart state, in addition to each
    # probe's same-object and fresh-measurement comparisons.
    order = files + list(reversed(files))
    result = subprocess.run([str(binary), *(str(path) for path in order)],
                            capture_output=True, text=True, check=True, timeout=1800)
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    if len(rows) != len(order) or not all(finite(row) for row in rows):
        raise ValueError("Missing or non-finite runtime output")
    unique = {}
    for path, row in zip(order, rows):
        if path.stem != row["md5"]:
            raise ValueError("Runtime output does not match requested chart")
        if row["md5"] in unique and unique[row["md5"]] != row:
            raise ValueError("Revisiting a chart after another chart changed runtime state")
        unique[row["md5"]] = row
    write(destination, rows)
    return unique


def main() -> None:
    runner_sha256 = sha(Path(__file__))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("installed", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cache-table", required=True)
    parser.add_argument("--catalog-file", default="charts-v54.tsv")
    parser.add_argument("--charts", type=Path, help="Optional directory of exact-MD5 original .bms files")
    parser.add_argument("--tools", type=Path, help="Explicit probe directory for reusing a verified build")
    parser.add_argument("--reuse-builds", action="store_true")
    args = parser.parse_args()
    args.baseline, args.installed, args.output = (p.resolve() for p in (args.baseline, args.installed, args.output))
    if args.output.is_relative_to(REPO):
        raise ValueError("Keep per-chart runtime evidence outside the repository")
    if args.output.exists():
        raise ValueError("Preserve previous integration results; choose a new output directory")
    args.output.mkdir(parents=True)
    synth = synthetic(args.output / "synthetic")
    originals = sorted(args.charts.resolve().glob("*.bms")) if args.charts else []
    if args.charts and not originals:
        raise ValueError("The requested original-chart directory is empty")
    for path in originals:
        if hashlib.md5(path.read_bytes()).hexdigest() != path.stem:
            raise ValueError("Original MD5 mismatch: " + path.name)
    files = list(synth.values()) + originals
    if len({path.stem for path in files}) != len(files):
        raise ValueError("Duplicate chart in integration inputs")
    write(args.output / "inputs-private.json", {
        "synthetic": {name: {"md5": path.stem, "sha256": sha(path)} for name, path in synth.items()},
        "originals": [{"md5": path.stem, "sha256": sha(path)} for path in originals],
    })
    tools_root = args.tools.resolve() if args.tools else args.output / "tools"
    builds = {}
    for label, native, tool in (("s", args.baseline, "product_probe"),
                                ("v54", args.installed, "product_probe"),
                                ("v54", args.installed, "cache_probe")):
        destination = tools_root / label
        if args.reuse_builds:
            evidence = check_build(native, destination, tool)
        else:
            evidence = build(native, destination, tool)
        builds[label + "/" + tool] = evidence
    reference = probe(tools_root / "s/product_probe", files, args.output / "s-native-private.json")
    candidate = probe(tools_root / "v54/product_probe", files, args.output / "v54-native-private.json")
    changes = {axis: [] for axis in AXES}
    for md5, old in reference.items():
        new = candidate[md5]
        for field in GAUGE_FIELDS:
            if old[field] != new[field]:
                raise ValueError("Radar update changed S gauge input/output " + field + " for " + md5)
        for axis, before, after in zip(AXES, old["scores"], new["scores"]):
            changes[axis].append(after - before)
            if axis not in ("NOTES", "JACK") and after != before:
                raise ValueError("Unrequested radar axis changed: " + axis + " for " + md5)
    cache = []
    # An ordinary native chart and an impossible-EASY chart exercise both a
    # populated EASY value and SQLite NULL. Actual originals are checked above.
    normal = synth["jumpstream"]
    cases = [(scenario, normal) for scenario in ("s", "sj", "both", "fresh", "summary", "timed")]
    cases.append(("both", synth["unreachable_easy"]))
    if originals:
        # Prefer the user's reported chart when present; this is an integration
        # fixture, not a newly independent performance evaluation.
        chosen = next((p for p in originals if p.stem == "3544024ea5deff997deb4ce2ce5dbfc2"), originals[0])
        cases.append(("both", chosen))
    binary = tools_root / "v54/cache_probe"
    for index, (scenario, path) in enumerate(cases):
        folder = args.output / f"cache-{index:02d}-{scenario}"
        setup = subprocess.run([str(binary), "setup", str(folder), str(path), path.stem,
                                args.cache_table, args.catalog_file, scenario],
                               capture_output=True, text=True, check=True, timeout=180)
        # Distinct process; no source path is supplied or inspected by this phase.
        reopen = subprocess.run([str(binary), "reopen", str(folder), "", path.stem,
                                 args.cache_table, args.catalog_file, scenario],
                                capture_output=True, text=True, check=True, timeout=120)
        cache.append({"case": index, "scenario": scenario,
                      "original": path in originals,
                      "setup": json.loads(setup.stdout), "reopen": json.loads(reopen.stdout)})
    # Check the source evidence again after execution to detect concurrent edits.
    for label, native, tool in (("s", args.baseline, "product_probe"),
                                ("v54", args.installed, "product_probe"),
                                ("v54", args.installed, "cache_probe")):
        check_build(native, tools_root / label, tool)
    if sha(Path(__file__)) != runner_sha256:
        raise ValueError("Integration runner changed during execution")
    summary = {
        "schema": "v54-runtime-integration-1", "original_charts": len(originals),
        "synthetic_charts": len(synth), "unique_charts": len(files),
        "visits_per_chart_per_runtime": 2, "measurements_per_visit": 2,
        "same_object_score_calls_per_visit": 2,
        "fits": 0, "human_play_measurements": 0, "independent_human_accuracy_claim": False,
        "gauge_fields_checked_exactly": list(GAUGE_FIELDS),
        "S_gauge_inputs_and_unrounded_predictions_exact": True,
        "same_chart_and_cross_chart_revisit_exact": True,
        "six_unmodified_axes_exact": True,
        "axis_changes": {axis: {"changed": sum(value != 0 for value in values),
                                "minimum": min(values), "maximum": max(values)}
                         for axis, values in changes.items()},
        "cache_table": args.cache_table, "catalog_file": args.catalog_file,
        "cache_cases": cache,
        "builds": {name: {"binary_sha256": evidence["binary_sha256"],
                           "dependencies": len(evidence["inputs"])} for name, evidence in builds.items()},
        "input_manifest_sha256": sha(args.output / "inputs-private.json"),
        "source_evidence_unchanged_after_execution": True,
        "integration_runner_sha256": runner_sha256,
        "windows_game_or_package_build": False,
    }
    write(args.output / "summary.json", summary)
    print(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
