"""Run and summarize S plus the narrowly scoped original-input candidate."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import subprocess

AXES = ("notes", "tech", "delay", "jack", "chord", "stamina", "scratch", "soflan")
MODELS = ("s", "assist", "source_clock")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(manifest, probe, destination, jobs):
    source = json.loads(manifest.read_text())
    if source["generator_sha256"] != digest(Path(__file__).with_name("controls.py")):
        raise ValueError("manifest was produced by a different generator revision")
    entries = source["charts"]
    destination.mkdir(parents=True, exist_ok=True)

    def measure(entry):
        path = manifest.parent / entry["path"]
        if digest(path) != entry["sha256"] or hashlib.md5(path.read_bytes()).hexdigest() != entry["md5"]:
            raise ValueError("synthetic source hash mismatch " + entry["case"])
        result = subprocess.run([str(probe), str(path)], check=True, capture_output=True, text=True)
        value = json.loads(result.stdout)
        if value["id"] != entry["md5"]:
            raise ValueError("unexpected native chart identity")
        return entry, value

    measured = []
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for i, item in enumerate(pool.map(measure, entries), 1):
            measured.append(item)
            if i % 120 == 0:
                print(f"completed {i}/{len(entries)}", flush=True)
    table = []
    lookup = {}
    for entry, value in measured:
        row = {key: entry[key] for key in ("case", "pattern", "bpm", "order", "md5", "sha256",
                                           "key_heads", "span_seconds", "keyboard_notes_per_second", "notes_probe")}
        for name, scores in (("s", value["s"]), ("assist", value["assist_candidate"]),
                             ("source_clock", value["input_candidate"])):
            row.update({f"{name}_{axis}": score for axis, score in zip(AXES, scores)})
        row.update({"original_rows": value["original_rows"], "grouped_rows": value["grouped_rows"]})
        row.update({"s_" + name: number for name, number in value["notes_path"].items()})
        row.update({key: value[key] for key in ("candidate_flow_a", "candidate_flow_b", "s_flow_a", "s_flow_b")})
        row.update(s_easy=value["easy"], s_hard=value["hard"])
        for model in MODELS[1:]:
            row[model + "_easy_if_shared"] = value[model + "_gauge_if_shared"][0]
            row[model + "_hard_if_shared"] = value[model + "_gauge_if_shared"][1]
        table.append(row)
        lookup[entry["pattern"], entry["bpm"], entry["order"]] = row
    with (destination / "controls.tsv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)

    negatives = [row for (entry, _), row in zip(measured, table)
                 if set(entry["row_widths"]) == {"1"}]
    single_groups = {
        "uniform_stream_or_single_rehit": [row for row in negatives if "split" not in row["pattern"] and "offset" not in row["pattern"]],
        "distinct_offsets_semantic_role_unvalidated": [row for row in negatives if "split" in row["pattern"] or "offset" in row["pattern"]],
    }
    positive = [row for row in table if row["pattern"] in ("jumpstream_2_1", "handstream_3_1", "wide_chords_2_3")]
    unchanged = max(abs(row[f"s_{axis}"] - row[f"{name}_{axis}"])
                    for row in table for axis in AXES[1:] for name in MODELS[1:])
    scratch, suffix, mirrors = [], [], []
    for bpm in source["bpms"]:
        for order in source["orders"]:
            js = lookup["jumpstream_2_1", bpm, order]
            plus = lookup["js_plus_scratch", bpm, order]
            scratch.append({"bpm": bpm, "order": order,
                            **{name: plus[name + "_notes"] - js[name + "_notes"] for name in MODELS}})
            hs = lookup["hs_then_blank", bpm, order]
            for tail in ("singles", "delay", "jack"):
                extra = lookup["hs_then_" + tail, bpm, order]
                suffix.append({"bpm": bpm, "order": order, "tail": tail,
                               **{name: extra[name + "_notes"] - hs[name + "_notes"] for name in MODELS}})
            if order < order[::-1]:
                for pattern in {row["pattern"] for row in table}:
                    a, b = lookup[pattern, bpm, order], lookup[pattern, bpm, order[::-1]]
                    mirrors.append({"bpm": bpm, "order": order, "pattern": pattern,
                                    **{name: b[name + "_notes"] - a[name + "_notes"] for name in MODELS}})

    summary = {
        "counts": {"conditions": len(table), "patterns": len({row["pattern"] for row in table}),
                   "bpms": source["bpms"], "layouts": source["orders"], "new_fits": 0,
                   "original_single_only_conditions": len(negatives), "genuine_js_hs_wide_conditions": len(positive)},
        "original_single_only": {name: {"nonzero": sum(row[name + "_notes"] > 0 for row in negatives),
                                          "maximum": max(row[name + "_notes"] for row in negatives)}
                                   for name in MODELS},
        "single_groups": {group: {"conditions": len(rows), "models": {
            name: {"nonzero": sum(row[name + "_notes"] > 0 for row in rows),
                   "maximum": max(row[name + "_notes"] for row in rows)} for name in MODELS}}
                          for group, rows in single_groups.items()},
        "genuine_js_hs_wide": {name: {"zero": sum(row[name + "_notes"] == 0 for row in positive),
                                      "minimum": min(row[name + "_notes"] for row in positive)}
                                for name in MODELS},
        "other_seven_axes_max_change": unchanged,
        "gauge_max_absolute_change_if_shared_actions_were_replaced": {
            model: {lamp: max(abs(row[model + "_" + lamp + "_if_shared"] - row["s_" + lamp]) for row in table)
                    for lamp in ("easy", "hard")} for model in MODELS[1:]},
        "scratch_notes_max_absolute_change": {name: max(abs(row[name]) for row in scratch) for name in MODELS},
        "mirror_notes_max_absolute_change": {name: max(abs(row[name]) for row in mirrors) for name in MODELS},
        "unrelated_suffix_notes": {name: {"changed": sum(abs(row[name]) > 1e-9 for row in suffix),
                                          "comparisons": len(suffix), "minimum_change": min(row[name] for row in suffix),
                                          "maximum_change": max(row[name] for row in suffix)}
                                    for name in MODELS},
        "suffix_details": suffix,
        "interpretation": "A zero-evidence input correction is a candidate, not a calibrated replacement for S or a solution to Qualia's role classification. Near-offset human play equivalence remains a separate validation requirement.",
    }
    (destination / "controls-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    provenance = {"manifest_sha256": digest(manifest), "probe_sha256": digest(probe),
                  "generator_sha256": digest(Path(__file__).with_name("controls.py")),
                  "runner_sha256": digest(Path(__file__)), "probe_cpp_sha256": digest(Path(__file__).with_name("probe.cpp")),
                  "candidate_sha256": digest(Path(__file__).with_name("notes_input.hpp")),
                  "synthetic_source_sha256": {entry["md5"]: entry["sha256"] for entry in entries}}
    (destination / "controls-provenance.json").write_text(json.dumps(provenance, indent=2) + "\n")
    print(json.dumps({key: value for key, value in summary.items() if key != "suffix_details"}, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("probe", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    run(args.manifest.resolve(), args.probe.resolve(), args.output.resolve(), args.jobs)
