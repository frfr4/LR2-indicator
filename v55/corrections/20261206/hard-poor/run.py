"""Reparse five verified originals; diagnose TOTAL-only changes without fitting."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
IDS = (
    "adc8062565ea3b203d5953d86c637d1d",
    "90709c02ee7092b30907df62ed3bed40",
    "87b137ad26eb67ffd0c171d7b2f5a245",
    "5beb02468f70abc4a7ffcd8e0736bbe4",
    "8bd56cf7937a7d812d1f8428e40eed13",
)
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOFLAN")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rules(state):
    result = {key: state[key] for key in (
        "TOTAL", "HARD_POOR_extra_cents", "HARD_missed_POOR_loss_pp", "HARD_BAD_loss_pp",
        "HARD_empty_POOR_loss_pp", "hard_after_one_missed_POOR_from_full",
        "hard_consecutive_missed_POOR_survival_count", "easy_gain_per_GREAT_pp", "gauge_flags")}
    extra = state["HARD_POOR_extra_cents"]
    result["UI_additional_POOR_text"] = f"HARD POOR {extra / 100:.2f}p" if extra > 0 else None
    result["EASY_display_suppressed_by_existing_gauge_flag"] = bool(state["gauge_flags"] & 8)
    return result


def main(args):
    args.runtime = args.runtime.resolve()
    args.private = args.private.resolve()
    args.scratch = args.scratch.resolve()
    assert not args.private.is_relative_to(REPO)
    assert not args.scratch.is_relative_to(REPO)
    args.scratch.mkdir(parents=True, exist_ok=True)
    reps_path = REPO / "v55/gauge/representatives.json"
    representatives = {row["md5"]: row for row in json.loads(reps_path.read_text())["selected"]}
    originals = [args.private / "representatives/charts" / (md + ".bms") for md in IDS]
    for md, path in zip(IDS, originals):
        assert path.stat().st_size == representatives[md]["original"]["bytes"]
        assert sha(path) == representatives[md]["original"]["sha256"]

    installed_path = args.runtime / "LR2/chart_radar/v54-install.json"
    installed = json.loads(installed_path.read_text())
    for relative, expected in installed["installed_sha256"].items():
        assert sha(args.runtime / relative) == expected
    runtime_before = {str(path.relative_to(args.runtime)): sha(path)
                      for path in sorted((args.runtime / "LR2/chart_radar").glob("*")) if path.is_file()}

    binary = args.scratch / "probe"
    dependencies = args.scratch / "probe.d"
    command = ["g++", "-std=c++17", "-O2", "-MMD", "-MF", str(dependencies),
               "-I", str(args.runtime / "LR2/chart_radar"), str(HERE / "probe.cpp"), "-o", str(binary)]
    subprocess.run(command, check=True, capture_output=True, text=True)
    raw = subprocess.check_output([str(binary), *map(str, originals)])
    raw_path = args.scratch / "native-details.jsonl"
    raw_path.write_bytes(raw)
    detailed = [json.loads(line) for line in raw.splitlines()]
    assert tuple(row["md5"] for row in detailed) == IDS
    dep_paths = shlex.split(dependencies.read_text().replace("\\\n", " ").split(":", 1)[1])
    provenance = {str(Path(p).relative_to(args.runtime)): sha(p)
                  for p in dep_paths if Path(p).is_relative_to(args.runtime)}
    assert runtime_before == {str(path.relative_to(args.runtime)): sha(path)
                              for path in sorted((args.runtime / "LR2/chart_radar").glob("*")) if path.is_file()}
    public = []
    for row in detailed:
        md = row["md5"]
        original, nominal = row["original"], row["default_TOTAL_counterfactual"]
        public.append({
            "md5": md, "title": representatives[md]["title"],
            "original_sha256": representatives[md]["original"]["sha256"],
            "heads": row["heads"], "judge_rank": row["judge_rank"],
            "role": "TOTAL rule diagnostic; not motion-error target" if md in IDS[:2]
                    else "user-selected next motion investigation seed; no numeric target assigned",
            "original": rules(original), "default_TOTAL_counterfactual": rules(nominal),
            "neutral_gauge_coordinates_exactly_equal": all(
                delta == 0 for delta in row["TOTAL_only_change_max_coordinate_difference"].values()),
            "neutral_HARD_exactly_equal": original["neutral_HARD_unrounded"] == nominal["neutral_HARD_unrounded"],
            "radar_exactly_equal": row["radar_exactly_equal"],
            "radar_delta_original_minus_default_TOTAL": {
                axis: round(a - b, 10)
                for axis, a, b in zip(AXES, original["radar"], nominal["radar"])},
        })
    result = {
        "schema": "v55-TOTAL-hard-poor-diagnostic-1",
        "created_at_KST": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds"),
        "research_start_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
        "released_build_source_commit": json.loads((REPO / "v54/builds/results/publication.json").read_text())["source_commit"],
        "installed_gauge_model": installed["gauge_model"], "installed_cache": installed["cache_table"],
        "method": "Adopted native parser/model; only decoded TOTAL replaced in memory by defaultGaugeTotal(heads). Notes, timing, layout seed and judge rank unchanged.",
        "counterfactual_limit": "The implementation default TOTAL is a controlled comparison, not a claim that the author's TOTAL should be changed.",
        "missed_POOR_limit": "100 pp applies to missed POOR before low-HP mitigation; empty POOR and BAD have different losses. GaugeInk prints additional cost only, without a literal plus sign.",
        "neutral_limit": "Neutral means the existing R/S model before explicit gauge costs. It is not a newly validated human difficulty label and is not directly displayed as an independent UI field.",
        "radar_limit": "Existing display axes retain TOTAL risk weighting in returns_o/open_n/contact/tempo_q. TOTAL-free gauge coordinates do not prove that every displayed radar axis is TOTAL invariant.",
        "charts": public,
        "aggregate": {
            "charts": len(public), "conditions": 2 * len(public),
            "neutral_gauge_coordinate_exact_pairs": sum(r["neutral_gauge_coordinates_exactly_equal"] for r in public),
            "neutral_HARD_exact_pairs": sum(r["neutral_HARD_exactly_equal"] for r in public),
            "all_eight_radar_exact_pairs": sum(r["radar_exactly_equal"] for r in public),
            "maximum_neutral_coordinate_difference": max(
                d for r in detailed for d in r["TOTAL_only_change_max_coordinate_difference"].values()),
            "maximum_neutral_HARD_difference": max(
                abs(r["original"]["neutral_HARD_unrounded"] - r["default_TOTAL_counterfactual"]["neutral_HARD_unrounded"])
                for r in detailed),
            "maximum_absolute_radar_difference": max(
                abs(d) for r in public for d in r["radar_delta_original_minus_default_TOTAL"].values()),
        },
        "new_fits": 0, "Windows_builds": 0, "product_files_changed": 0, "outside808_opened": False,
        "new_human_accuracy_claim": False,
        "private_details_sha256": sha(raw_path),
        "source_sha256": {"probe.cpp": sha(HERE / "probe.cpp"), "run.py": sha(Path(__file__)),
                          "historical_representatives.json": sha(reps_path),
                          "v54-install.json": sha(installed_path)},
        "native_binary_sha256": sha(binary),
        "native_compiler": subprocess.check_output(["g++", "--version"], text=True).splitlines()[0],
        "native_header_sha256": provenance,
        "private_storage": "Detailed per-chart lamp predictions and unrounded intermediate predictions are retained outside Git; no player records or target values were opened.",
    }
    (HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result["aggregate"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runtime", type=Path)
    parser.add_argument("private", type=Path, help="Existing v55-private/gauge with representative originals")
    parser.add_argument("scratch", type=Path, help="Private output/build directory outside the Git repository")
    main(parser.parse_args())
