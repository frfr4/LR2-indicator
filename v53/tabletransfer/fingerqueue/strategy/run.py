"""Compare explicit input plans without fitting or changing the adopted v53S model."""
import argparse
from collections import Counter
import csv
from fractions import Fraction
import gzip
import hashlib
import io
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess

from engine_controls import replay
from plans import METHODS, load_chart, merge_actions, plan

HERE = Path(__file__).resolve().parent
RATES = (1., 1.3, 1.5)


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def gauge(exe, chart, targets, actions, lo, hi, rate, mode, entry, suffix_from=None):
    notes = sorted(((n.time*1000/rate, n.lane % 8, lo <= n.beat < hi)
                    for n in targets), key=lambda n: (n[0], n[1]))
    events = replay(exe, notes, sorted(actions.items()), rank=chart["rank"],
                    heads=chart["heads"], total=chart["total"], entry=entry, gauge=mode)
    focus = [r for r in events if r["focus"]]
    grades = Counter(r["grade"] for r in focus)
    hp = [entry] + [r["hp"] for r in focus]
    target_count = sum(lo <= n.beat < hi for n in targets)
    consumed = sum(grades[g] for g in range(1, 6))
    if consumed > target_count or (mode == 3 and consumed != target_count):
        raise ValueError("incorrect target consumption")
    result = dict(pg=grades[5], great=grades[4], good=grades[3], bad=grades[2],
                miss_poor=grades[1], empty_poor=grades[0], unjudged=target_count-consumed,
                minimum=min(hp), end=hp[-1], failed=mode == 1 and hp[-1] < 2,
                neighbor_offgrade=sum(not r["focus"] and r["grade"] != 5 for r in events))
    if suffix_from is not None:
        by_lane = {lane:[] for lane in range(8)}
        for n in sorted(targets, key=lambda n:(n.time, n.lane % 8)):
            by_lane[n.lane % 8].append(n)
        following = [e for e in events if by_lane[e["lane"]][e["index"]].beat >= suffix_from]
        result["suffix_non_pg"] = sum(1 <= e["grade"] < 5 for e in following)
        result["suffix_empty_poor"] = sum(e["grade"] == 0 for e in following)
        result["suffix_consumed"] = sum(e["grade"] >= 1 for e in following)
        assert result["suffix_consumed"] == sum(n.beat >= suffix_from for n in targets)
    return result


def hands(exe, focus, prefix):
    if set(focus) & set(prefix):
        # Avoid assigning an entire physical chord to the wrong focus denominator.
        raise ValueError("context/focus share a physical polling tick")
    physical = merge_actions(prefix, focus)
    data = [str(len(physical))]
    data.extend(f"{tick/1000:.17g} {mask >> 1} {mask & 1} {int(tick in focus)}"
                for tick, mask in physical.items())
    text = subprocess.check_output([str(exe)], input="\n".join(data)+"\n", text=True)
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    for row in rows:
        for k in row:
            if k not in ("order", "device"):
                row[k] = float(row[k])
                if not math.isfinite(row[k]):
                    raise ValueError("nonfinite physical demand")
    if len(rows) != 24:
        raise ValueError("missing placement/device/reflection condition")
    for row in rows:
        if row["reflected"]:
            continue
        mirror, = [r for r in rows if (r["order"], r["device"], r["reflected"]) ==
                   (row["order"], row["device"], 1)]
        if any(row[k] != mirror[k] for k in row if k != "reflected"):
            raise ValueError("whole-hand and deck reflection changed aggregate demand")
    return rows


def write_table(path, rows):
    if not rows:
        raise ValueError("empty result table")
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode()
    path.write_bytes(gzip.compress(raw, mtime=0) if path.suffix == ".gz" else raw)


def run(manifest, charts, tools, output):
    os.umask(0o077)
    output.mkdir(parents=True, exist_ok=False)
    manifest_data = json.loads(manifest.read_text())
    manifest_sha = fingerprint(manifest)
    code_sha = {p.name:fingerprint(p) for p in sorted(HERE.iterdir()) if p.suffix in (".py", ".cpp")}
    binary_sha = {name:fingerprint(tools/name) for name in ("engine", "hand", "source")}
    measurements, hand_rows, rejected = [], [], []
    trial_count = engine_runs = 0
    # Detailed source-target associations stay outside the public repository.
    audit = output / "target-press-audit.jsonl.gz"
    with gzip.open(audit, "wt", encoding="utf-8") as target_audit:
        for source in manifest_data["charts"]:
            chart = load_chart(charts/(source["md5"]+".bms"), tools/"source", source["sha256"])
            for name, (bar_lo, bar_hi) in source["ranges"].items():
                lo, hi = chart["bar_beats"][bar_lo], chart["bar_beats"][bar_hi]
                outer_lo = chart["bar_beats"][max(0, bar_lo-1)]
                outer_hi = chart["bar_beats"][min(chart["bars"], bar_hi+1)]
                targets = [n for n in chart["targets"] if lo <= n.beat < hi]
                before = [n for n in chart["targets"] if n.beat < lo]
                neighbors = [n for n in chart["targets"] if outer_lo <= n.beat < outer_hi and not lo <= n.beat < hi]
                suffix = [n for n in chart["targets"] if n.beat >= hi]
                for rate in RATES:
                    preparation_error = None
                    try:
                        prefix = plan(before, chart["bpm"], chart["rank"], rate, "exact", 0)["actions"]
                        neighbor = plan(neighbors, chart["bpm"], chart["rank"], rate, "exact", 0)["actions"]
                        after = plan(suffix, chart["bpm"], chart["rank"], rate, "exact", 0)["actions"]
                    except ValueError as exc:
                        preparation_error = "exact context schedule: " + str(exc)
                    for method in METHODS:
                        perturbations = [(0, 1)] if method == "exact" else [(0, 1), (24, 1), (24, -1)]
                        for amplitude, phase in perturbations:
                            key = dict(md5=chart["md5"], section=name, rate=rate, method=method,
                                       jitter_ms=amplitude, first_sign=phase)
                            trial_count += 1
                            try:
                                if preparation_error:
                                    raise ValueError(preparation_error)
                                p = plan(targets, chart["bpm"], chart["rank"], rate, method, lo, amplitude, phase)
                                isolated = hands(tools/"hand", p["actions"], {})
                                warmed = hands(tools/"hand", p["actions"], prefix)
                                combined = merge_actions(neighbor, p["actions"])
                                together = sorted(targets+neighbors, key=lambda n: (n.time, n.lane))
                                scores = {}
                                for tag, mode, entry in (("hard", 1, 80), ("easy", 3, 20)):
                                    ctx = gauge(tools/"engine", chart, together, combined, lo, hi, rate, mode, entry)
                                    iso = gauge(tools/"engine", chart, targets, p["actions"], lo, hi, rate, mode, entry)
                                    engine_runs += 2
                                    scores.update({tag+"_"+k: v for k, v in ctx.items()})
                                    scores[tag+"_context_diff"] = any(ctx[k] != iso[k] for k in ctx if k != "neighbor_offgrade")
                                # Schedule the remainder at source times. Pending focus targets can still
                                # consume these presses, so scheduled exact input is not a PG guarantee.
                                tail = gauge(tools/"engine", chart, chart["targets"],
                                             merge_actions(prefix, p["actions"], after), lo, chart["bar_beats"][-1], rate, 3, 20,
                                             suffix_from=hi)
                                engine_runs += 1
                                row = dict(**key, bar_lo=bar_lo, bar_hi_exclusive=bar_hi,
                                           duration_seconds=float(hi-lo)*60/chart["bpm"]/rate,
                                           original_heads=len(targets), original_key_heads=sum(n.lane < 8 for n in targets),
                                           full_chart_heads=chart["heads"], total=chart["total"], rank=chart["rank"],
                                           key_groups=p["key_groups"], merged_repeated_heads=p["merged_repeated_heads"],
                                           geometric_good_margin_ms=p["geometric_good_margin_ms"],
                                           engine_good_margin_ms=p["engine_good_margin_ms"],
                                           **scores, easy_scheduled_suffix_end=tail["end"],
                                           easy_scheduled_suffix_non_pg=tail["suffix_non_pg"],
                                           easy_scheduled_suffix_empty_poor=tail["suffix_empty_poor"],
                                           exact_suffix_heads=len(suffix))
                                for state, rows in (("isolated", isolated), ("warmed", warmed)):
                                    for condition in rows:
                                        hand_rows.append(dict(**key, state=state, **condition))
                                    physical = rows[0]
                                    row[state+"_physical_key_presses"] = physical["key_presses"]
                                    row[state+"_max_grip"] = physical["max_grip"]
                                    row[state+"_min_same_key_ms"] = physical["min_same_key_ms"]
                                    for device in ("keys", "pad"):
                                        selected = [r for r in rows if r["device"] == device and not r["reflected"]]
                                        for metric in ("effort_fourth", "return_fourth", "chord_peak", "wheel_fourth"):
                                            values = [r[metric] for r in selected]
                                            for statistic, value in (("min", min(values)), ("median", median(values)), ("max", max(values))):
                                                row[f"{state}_{device}_{metric}_{statistic}"] = value
                                measurements.append(row)
                                target_audit.write(json.dumps(dict(**key, targets=[dict(id=n.id, lane=n.lane, beat=str(n.beat),
                                                                                      original_seconds=n.time) for n in targets],
                                                                  assignments=p["assignments"]), separators=(",", ":"))+"\n")
                            except ValueError as exc:
                                rejected.append(dict(**key, reason=str(exc)))
            print(source["md5"], "completed", len(measurements), "invalid plans", len(rejected), flush=True)
    write_table(output/"scenarios.tsv", measurements)
    write_table(output/"hands.tsv.gz", hand_rows)
    (output/"rejected.json").write_text(json.dumps(rejected, indent=2)+"\n")
    if (manifest_sha != fingerprint(manifest) or
        code_sha != {p.name:fingerprint(p) for p in sorted(HERE.iterdir()) if p.suffix in (".py", ".cpp")} or
        binary_sha != {name:fingerprint(tools/name) for name in binary_sha}):
        raise ValueError("source code, manifest or binaries changed during experiment")
    summary = dict(baseline="v53S", adoption="research_only_keep_S", fit_count=0, actual_player_runs=0,
                   source_manifest_sha256=manifest_sha, charts=len(manifest_data["charts"]),
                   chart_sections=sum(len(r["ranges"]) for r in manifest_data["charts"]),
                   attempted_conditions=trial_count, completed_conditions=len(measurements),
                   rejected_conditions=len(rejected), engine_replays=engine_runs,
                   hand_conditions=len(hand_rows), layouts=6, devices=2, reflection_controls=2,
                   physical_states=2, hard_entry_hp=80, easy_entry_hp=20,
                   rates=list(RATES), methods=list(METHODS),
                   input_and_code_sha256=code_sha, binary_sha256=binary_sha,
                   output_sha256={name:fingerprint(output/name) for name in ("scenarios.tsv", "hands.tsv.gz", "rejected.json")},
                   limits=["No new player observations, fitted coefficients or absolute difficulty accuracy.",
                           "Known examples and unlabelled support-selected charts, not a new protected holdout.",
                           "Constant BPM, ordinary SP7 notes and RANK 0..3 only; original measure lengths preserved.",
                           "Finger mapping is the fixed S approximation; no freedom-of-fingering or player skill fit.",
                           "Timing perturbations move a whole key group; scratch remains exact.",
                           "EASY remainder inputs are scheduled at original times; pending targets can still cause non-PG judgements."])
    (output/"run.json").write_text(json.dumps(summary, indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k not in ("input_and_code_sha256", "output_sha256", "limits")}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "charts", "tools", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    run(*(getattr(args, name).resolve() for name in ("manifest", "charts", "tools", "output")))
