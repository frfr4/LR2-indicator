"""Reproduce Flow A/B on genuine disjoint single-note clocks without offsets.

Synthetic BMS and executable snapshots stay outside the repository. Public
output contains structural counts, hashes, and native model results only.
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from math import isfinite, lcm
from pathlib import Path
import random
import subprocess


CHANNELS = ("11", "12", "13", "14", "15", "18", "19")
AXES = ("notes", "tech", "delay", "jack", "chord", "stamina", "scratch", "soflan")
DEFAULTS = (
    ("disjoint_random_4096", 4096, 2026120501, False),
    ("disjoint_random_8192", 8192, 2026120502, False),
    ("regular_single_cycle_8192", 8192, 2026120502, True),
)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def lane_sequence(count, seed, regular):
    rng = random.Random(seed)
    lanes = []
    for i in range(count):
        choices = [lane for lane in range(7) if not lanes or lane != lanes[-1]]
        lanes.append(i % 7 if regular else rng.choice(choices))
    if any(a == b for a, b in zip(lanes, lanes[1:])):
        raise ValueError("the single-note control contains an adjacent rehit")
    return lanes


def encode_bms(name, lanes, bpm):
    # Exactly one note per 1/8 beat. No offset pairs, simultaneous rows,
    # variable tempo, LN, scratch, or boundary notes are introduced.
    bins = defaultdict(list)
    for i, lane in enumerate(lanes):
        beat = Fraction(i, 8)
        bar = int(beat // 4)
        bins[bar, CHANNELS[lane]].append((beat - 4 * bar) / 4)
    text = ["#PLAYER 1", "#TITLE NOTES single audit " + name,
            "#ARTIST OpenLR2 synthetic physical control", "#BPM " + str(bpm),
            "#RANK 2", "#TOTAL 400", "#WAV01 silent.wav"]
    for (bar, channel), positions in sorted(bins.items()):
        if bar > 999:
            raise ValueError("control exceeds three-digit BMS bar range")
        width = lcm(*(x.denominator for x in positions))
        row = ["00"] * width
        for position in positions:
            slot = position * width
            if slot.denominator != 1 or row[int(slot)] != "00":
                raise ValueError("invalid synthetic note serialization")
            row[int(slot)] = "01"
        text.append(f"#{bar:03}{channel}:" + "".join(row))
    return ("\n".join(text) + "\n").encode("ascii")


def finite_scores(value, key):
    scores = value[key]
    if len(scores) != len(AXES) or not all(isfinite(x) for x in scores):
        raise ValueError("invalid score vector " + key)
    return dict(zip(AXES, scores))


def run(probe, private, summary_path, bpm=150):
    if bpm <= 0:
        raise ValueError("positive BPM required")
    repo = Path(__file__).resolve().parents[2]
    if private.is_relative_to(repo):
        raise ValueError("synthetic BMS and executable snapshots must be outside the repository")
    probe_bytes = probe.read_bytes()
    probe_hash = sha256(probe_bytes)
    if sha256(probe.read_bytes()) != probe_hash:
        raise ValueError("probe changed while taking its execution snapshot")
    snapshot = private / "probes" / probe_hash
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    if snapshot.exists() and snapshot.read_bytes() != probe_bytes:
        raise ValueError("existing executable snapshot differs")
    if not snapshot.exists():
        snapshot.write_bytes(probe_bytes)
        snapshot.chmod(0o700)
    charts = private / "charts"
    raw_results = private / "native" / probe_hash
    charts.mkdir(parents=True, exist_ok=True)
    raw_results.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, count, seed, regular in DEFAULTS:
        lanes = lane_sequence(count, seed, regular)
        data = encode_bms(name, lanes, bpm)
        md5 = hashlib.md5(data).hexdigest()
        path = charts / (md5 + ".bms")
        if path.exists() and path.read_bytes() != data:
            raise ValueError("existing synthetic BMS differs")
        path.write_bytes(data)
        result = subprocess.run([str(snapshot), str(path)], capture_output=True,
                                text=True, check=True)
        value = json.loads(result.stdout)
        if value["id"] != md5 or value["heads"] != count:
            raise ValueError("native decoder did not reproduce the synthetic identity or head count")
        if value["original_rows"] != count or value["grouped_rows"] != count:
            raise ValueError("single audit is confounded by original or prepared simultaneity")
        if abs(value["notes_path"]["motor"]) > 1e-12:
            raise ValueError("single audit unexpectedly has a nonzero Flow motor")
        if value["candidate_flow_a"] != 0 or value["candidate_flow_b"] != 0:
            raise ValueError("candidate admitted chord-free single transitions to Flow A/B")
        scores = {"s": finite_scores(value, "s"),
                  "assist": finite_scores(value, "assist_candidate"),
                  "source_clock": finite_scores(value, "input_candidate")}
        row = {
            "case": name, "seed": seed, "regular": regular, "bpm": bpm,
            "md5": md5, "sha256": sha256(data), "source_bytes": len(data),
            "heads": count, "keyboard_rows": count, "row_widths": {"1": count},
            "original_rows": value["original_rows"], "grouped_rows": value["grouped_rows"],
            "adjacent_same_lane_pairs": 0, "scratch_heads": 0, "held_heads": 0,
            "row_interval_ms": 7500 / bpm,
            "span_seconds": (count - 1) * 7.5 / bpm,
            "lane_heads": [Counter(lanes)[lane] for lane in range(7)],
            "scores": scores, "s_flow_a": value["s_flow_a"], "s_flow_b": value["s_flow_b"],
            "candidate_flow_a": value["candidate_flow_a"], "candidate_flow_b": value["candidate_flow_b"],
            "s_notes_path": value["notes_path"],
            "other_seven_axes_max_change": max(abs(scores[model][axis] - scores["s"][axis])
                                                for model in ("assist", "source_clock")
                                                for axis in AXES[1:]),
        }
        # A snapshot preserves optional diagnostics added by the shared probe
        # without treating baseline-only lamp outputs as a candidate comparison.
        (raw_results / (md5 + ".json")).write_text(json.dumps(value, indent=2) + "\n")
        rows.append(row)
        print(json.dumps({"case": name, "notes": {k: v["notes"] for k, v in scores.items()},
                          "flow_a": value["s_flow_a"], "flow_b": value["s_flow_b"],
                          "grouped_rows": value["grouped_rows"]}), flush=True)
    confirmed = [r["case"] for r in rows if r["scores"]["s"]["notes"] > 0
                 and r["scores"]["assist"]["notes"] == 0]
    summary = {
        "schema": "openlr2-single-flow-audit-1", "conditions": len(rows), "new_fits": 0,
        "confirmed_ab_only_single_cases": confirmed,
        "interpretation": "Original disjoint single-note rows, uniform original clocks, zero Flow motor, and unchanged grouped-row counts isolate A/B evidence. This is not an accuracy test on private songs or a label for near-offset chords.",
        "provenance": {"runner_sha256": sha256(Path(__file__).read_bytes()),
                       "probe_snapshot_sha256": probe_hash,
                       "supplied_binary_source_relationship": "Execution is pinned to the copied binary bytes; this runner does not establish how the supplied binary was compiled."},
        "results": rows,
    }
    if sha256(snapshot.read_bytes()) != probe_hash:
        raise ValueError("executable snapshot changed during measurement")
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"confirmed": confirmed, "summary": str(summary_path)}), flush=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("--summary", type=Path, default=Path(__file__).with_name("results") / "single-audit.json")
    parser.add_argument("--bpm", type=int, default=150)
    args = parser.parse_args()
    run(args.probe.resolve(), args.private.resolve(), args.summary.resolve(), args.bpm)
