"""Mechanism checks and complete public-table accounting for the strategy study."""
import argparse
from collections import defaultdict
import csv
from fractions import Fraction
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
import tempfile

from engine_controls import main as engine_checks, replay
from plans import Target, METHODS, plan, load_chart


def read(path):
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    return list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))


def mechanism(tools):
    engine_checks(tools/"engine")
    result = subprocess.check_output([str(tools/"hand_check")], text=True).strip()
    same = [Target(0, Fraction(4), 1., 1), Target(1, Fraction(17, 4), 1.0625, 1)]
    apart = [same[0], Target(1, Fraction(17, 4), 1.0625, 2)]
    for targets, repeated in ((same, 1), (apart, 0)):
        trial = plan(targets, 240., 2, 1., "eighth_mid", Fraction(4))
        assert trial["original_heads"] == 2 and trial["key_groups"] == 1
        assert trial["merged_repeated_heads"] == repeated
        notes = [(n.time*1000, n.lane, True) for n in targets]
        events = replay(tools/"engine", notes, list(trial["actions"].items()), heads=2, total=300, gauge=3)
        assert sum(r["grade"] >= 1 for r in events) == 2
        assert any(r["grade"] < 3 for r in events) == bool(repeated)
        split = plan(targets, 240., 2, 1., "eighth_split", Fraction(4))
        assert split["merged_repeated_heads"] == 0
        assert split["key_groups"] == 1+repeated
        events = replay(tools/"engine", notes, list(split["actions"].items()), heads=2, total=300, gauge=3)
        assert len(events) == 2 and all(r["grade"] >= 3 for r in events)
    # A 62.5ms span fits a rank-2 100ms half-window, but not rank-0 at a late fixed phase.
    margin = plan(apart, 240., 0, 1., "eighth_start", Fraction(4))
    assert margin["engine_good_margin_ms"] < 0
    # Original identity is retained even in a deliberately lossy physical plan.
    assert [a["target_id"] for a in trial["assignments"]] == [0, 1]
    bad = "2\n0 1 0 0\n0.05 1 0 1\n"
    out = list(csv.DictReader(io.StringIO(subprocess.check_output([str(tools/"hand")], input=bad, text=True)), delimiter="\t"))
    assert len(out) == 24 and all(float(r["min_same_key_ms"]) == 50 for r in out)
    assert all(float(r["return_mean"]) > 0 and int(r["key_presses"]) == 1 for r in out)
    # An exact-timed suffix press may consume a pending earlier target instead.
    from run import gauge
    from plans import merge_actions
    focus = [Target(0, Fraction(9), .9, 1), Target(1, Fraction(19, 2), .95, 1),
             Target(2, Fraction(99, 10), .99, 1)]
    suffix = [Target(3, Fraction(10), 1., 1)]
    first = plan(focus, 600., 2, 1., "eighth_mid", Fraction(9))["actions"]
    after = plan(suffix, 600., 2, 1., "exact", Fraction(10))["actions"]
    tail = gauge(tools/"engine", dict(rank=2, heads=1000, total=300), focus+suffix,
                 merge_actions(first, after), Fraction(9), Fraction(11), 1., 3, 20,
                 suffix_from=Fraction(10))
    assert tail["suffix_consumed"] == 1 and tail["suffix_non_pg"] == 1
    assert tail["miss_poor"] == 1 and tail["end"] < 20
    # A decoder double must not move a downbeat across an exact decimal bar boundary.
    raw = b"#PLAYER 1\n#BPM 120\n#RANK 2\n#TOTAL 300\n#00102:1.6666667\n#00111:01\n#00211:01\n"
    with tempfile.TemporaryDirectory(dir=tools.parent) as folder:
        chart_path = Path(folder)/(hashlib.md5(raw).hexdigest()+".bms")
        chart_path.write_bytes(raw)
        decoded = load_chart(chart_path, tools/"source")
        assert decoded["targets"][1].beat == decoded["bar_beats"][2] == Fraction(26666667, 2500000)
    return dict(hand_reference=result, same_key_and_distinct_key_controls=4,
                fixed_rank_margin=True, context_to_focus_return_ms=50,
                scheduled_exact_suffix_can_miss=True, decimal_bar_boundary_preserved=True)


def archive(directory, manifest):
    summary = json.loads((directory/"run.json").read_text())
    source = json.loads(manifest.read_text())
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == summary["source_manifest_sha256"]
    for name, digest in summary["output_sha256"].items():
        assert hashlib.sha256((directory/name).read_bytes()).hexdigest() == digest
    rows = read(directory/"scenarios.tsv")
    hands = read(directory/"hands.tsv.gz")
    rejected = json.loads((directory/"rejected.json").read_text())
    fields = ("md5", "section", "rate", "method", "jitter_ms", "first_sign")
    key = lambda row: tuple(str(row[k]) for k in fields)
    by = {key(r):r for r in rows}
    assert len(by) == len(rows) == summary["completed_conditions"]
    assert len(rejected) == summary["rejected_conditions"]
    assert summary["attempted_conditions"] == 39*sum(len(c["ranges"]) for c in source["charts"])
    assert len(rows)+len(rejected) == summary["attempted_conditions"]
    assert summary["fit_count"] == summary["actual_player_runs"] == 0
    assert summary["adoption"] == "research_only_keep_S"
    charts = {r["md5"]:r for r in source["charts"]}
    grouped = defaultdict(list)
    for h in hands:
        grouped[key(h)].append(h)
    assert set(grouped) == set(by) and len(hands) == summary["hand_conditions"] == 48*len(rows)
    reflection_pairs = 0
    for k, row in by.items():
        expected = charts[row["md5"]]
        assert int(row["full_chart_heads"]) == expected["heads"]
        assert int(row["total"]) == expected["total"] and int(row["rank"]) == expected["rank"]
        assert [int(row["bar_lo"]), int(row["bar_hi_exclusive"])] == expected["ranges"][row["section"]]
        for gauge in ("hard", "easy"):
            consumed = sum(int(row[gauge+"_"+g]) for g in ("pg", "great", "good", "bad", "miss_poor", "unjudged"))
            assert consumed == int(row["original_heads"])
        if row["method"] == "exact":
            assert all(int(row[tag+"_pg"]) == int(row["original_heads"]) for tag in ("hard", "easy"))
        seen = set()
        for h in grouped[k]:
            condition = h["state"], h["order"], h["device"], h["reflected"]
            assert condition not in seen
            seen.add(condition)
            if int(row["merged_repeated_heads"]) == 0:
                assert int(float(h["key_presses"])) == int(row["original_key_heads"])
            if float(h["reflected"]) == 0:
                mirror, = [other for other in grouped[k] if (other["state"], other["order"], other["device"], float(other["reflected"])) ==
                           (h["state"], h["order"], h["device"], 1)]
                assert all(h[name] == mirror[name] for name in h if name != "reflected")
                reflection_pairs += 1
        assert len(seen) == 48
    speed = defaultdict(list)
    for h in hands:
        if h["method"] == "exact" and float(h["reflected"]) == 0:
            speed[h["md5"], h["section"], h["state"], h["order"], h["device"]].append(h)
    speed_pairs, speed_reversals = 0, []
    for group, series in speed.items():
        series.sort(key=lambda h:float(h["rate"]))
        for a,b in zip(series,series[1:]):
            for metric in ("rate_fourth", "return_fourth", "endurance_fourth"):
                speed_pairs += 1
                if float(a[metric]) > float(b[metric])+1e-10:
                    speed_reversals.append(dict(group=group, metric=metric, slow=a[metric], fast=b[metric]))
    # These are raw hand channels, not a newly certified JACK score.
    check = dict(passed=True, conditions=len(rows), invalid_conditions=len(rejected),
                 whole_reflection_pairs=reflection_pairs, exact_plan_hand_speed_comparisons=speed_pairs,
                 exact_plan_hand_speed_reversals=speed_reversals,
                 hard_neighbor_changes=sum(r["hard_context_diff"] == "True" for r in rows),
                 easy_neighbor_changes=sum(r["easy_context_diff"] == "True" for r in rows),
                 fits=0, baseline="S")
    return check


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", type=Path)
    parser.add_argument("--results", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = dict(mechanisms=mechanism(args.tools.resolve()))
    if args.results:
        if not args.manifest:
            parser.error("--manifest is required with --results")
        report["archive"] = archive(args.results, args.manifest)
    text = json.dumps(report, ensure_ascii=False, indent=2)+"\n"
    if args.output:
        args.output.write_text(text)
    print(text, end="")
