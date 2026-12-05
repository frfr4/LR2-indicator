"""Audit the explicit Qualia chart and a previously selected public-clock cohort."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
import subprocess

AXES = ("notes", "tech", "delay", "jack", "chord", "stamina", "scratch", "soflan")
QUALIA = "3544024ea5deff997deb4ce2ce5dbfc2"
QUALIA_SHA = "461aec21034e4cf0d96bd69fe62b092aeb61af2c0d78fa8aab1c643104ee38d4"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(previous, qualia, probe, output):
    prior = json.loads((previous / "cohort.json").read_text())
    sources = [{"md5": QUALIA, "sha256": QUALIA_SHA, "title": "Qualia [長距離走]",
                "table": "overjoy", "level": 3, "path": qualia}]
    sources += [{**entry, "path": previous / "charts" / (entry["md5"] + ".bms")}
                for entry in prior["charts"] if entry["md5"] != QUALIA]
    for entry in sources:
        if digest(entry["path"]) != entry["sha256"] or hashlib.md5(entry["path"].read_bytes()).hexdigest() != entry["md5"]:
            raise ValueError("source identity mismatch " + entry["md5"])
    measured = subprocess.check_output([str(probe), *[str(entry["path"]) for entry in sources]], text=True)
    values = [json.loads(line) for line in measured.splitlines()]
    if len(values) != len(sources):
        raise ValueError("incomplete native output")
    repository = Path(__file__).resolve().parents[2]
    with gzip.open(repository / "v53/fingering/results/charts-v53s.tsv.gz", "rt") as stream:
        catalog = {row[0]: row for row in csv.reader(stream, delimiter="\t")}
    rows = []
    timed_errors = []
    for entry, value in zip(sources, values):
        if entry["md5"] != value["id"]:
            raise ValueError("wrong output ordering")
        row = {key: entry[key] for key in ("md5", "sha256", "title", "table", "level")}
        row.update({key: value[key] for key in ("heads", "total", "judge", "easy", "hard", "original_rows", "grouped_rows")})
        for model, name in (("s", "s"), ("assist", "assist_candidate"), ("source_clock", "input_candidate")):
            row.update({model + "_" + axis: score for axis, score in zip(AXES, value[name])})
        for model in ("assist", "source_clock"):
            for i, lamp in enumerate(("easy", "hard")):
                row[model + "_" + lamp + "_if_shared"] = value[model + "_gauge_if_shared"][i]
        published = catalog.get(entry["md5"])
        row["catalog_mode"] = published[-1] if published else "absent"
        row["catalog_max_axis_difference"] = max(abs(a-float(b)) for a, b in zip(value["s"], published[1:9])) if published else ""
        if row["catalog_mode"] == "timed":
            timed_errors.append(row["catalog_max_axis_difference"])
        rows.append(row)
        if entry["md5"] == QUALIA:
            (output / "qualia-baseline.json").write_text(json.dumps(value, indent=2) + "\n")
    with (output / "real-charts.tsv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary = {
        "charts": len(rows), "previously_selected_charts": len(prior["charts"]), "new_fits": 0,
        "selection": "Qualia is the investigated example; all other charts reuse the earlier strategy cohort selected before this audit. They are not a new representative or independent validation sample.",
        "table_levels": sorted({row["table"] + ":" + str(row["level"]) for row in rows}),
        "timed_catalog_comparisons": len(timed_errors), "timed_catalog_max_axis_difference": max(timed_errors, default=0),
        "other_seven_axes_max_change": max(abs(row[model + "_" + axis] - row["s_" + axis])
                                            for row in rows for model in ("assist", "source_clock") for axis in AXES[1:]),
        "gauge_max_absolute_change_if_shared_actions_were_replaced": {
            model: {lamp: max(abs(row[model + "_" + lamp + "_if_shared"] - row[lamp]) for row in rows)
                    for lamp in ("easy", "hard")} for model in ("assist", "source_clock")},
        "provenance": {"previous_cohort_sha256": digest(previous / "cohort.json"), "probe_sha256": digest(probe),
                       "runner_sha256": digest(Path(__file__))},
    }
    (output / "real-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous_private_cohort", type=Path)
    parser.add_argument("qualia_bms", type=Path)
    parser.add_argument("probe", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    run(args.previous_private_cohort.resolve(), args.qualia_bms.resolve(), args.probe.resolve(), args.output.resolve())
