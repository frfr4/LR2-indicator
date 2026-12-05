"""Audit native S note times and hand partitions; keep passage-level output outside Git."""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import subprocess
import csv

REPO = Path(__file__).resolve().parents[2]
ORDERS = ("1234567", "7654321", "1357246", "6427531", "1324657", "7564231")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rational(value):
    beat = Fraction(value).limit_denominator(1_000_000)
    if abs(float(beat) - float(value)) > 1e-8:
        raise ValueError("native beat cannot be represented within audit tolerance")
    return beat


def bar_clock(raw):
    # This is only a label map. Actual times always come from the native decoder.
    if re.search(rb"(?im)^\s*#(?:IF|ELSEIF|ELSE|RANDOM|SETRANDOM)\b", raw):
        return None
    lengths, highest = {}, 0
    for line in raw.splitlines():
        m = re.match(rb"\s*#(\d{3})([0-9A-Za-z]{2}):\s*(.*?)\s*$", line)
        if not m:
            continue
        bar = int(m[1])
        highest = max(highest, bar)
        if m[2] == b"02":
            length = 4 * Fraction(m[3].decode("ascii"))
            if length <= 0:
                raise ValueError("nonpositive source measure length")
            lengths[bar] = length
    starts = [Fraction(0)]
    for bar in range(highest + 1):
        starts.append(starts[-1] + lengths.get(bar, Fraction(4)))
    return starts


def location(beat, starts):
    if starts is None:
        return {"beat": str(beat), "measure": None}
    bar = bisect_right(starts, beat) - 1
    return {"beat": str(beat), "measure": bar, "beat_in_measure": str(beat - starts[bar])}


def native(chart, exe):
    raw = subprocess.check_output([str(exe), str(chart)])
    notes, bpms, stops = [], [], []
    metadata = None
    for line in raw.decode().splitlines():
        kind, *fields = line.split()
        if kind == "M":
            rank, total, heads = int(fields[0]), float(fields[1]), int(fields[2])
            if not math.isfinite(total):
                raise ValueError("nonfinite native TOTAL")
            if total.is_integer():
                total = int(total)
            metadata = {"rank": rank, "TOTAL": total, "judged_heads": heads}
        elif kind == "B":
            beat, bpm = fields
            bpms.append({"beat": str(rational(beat)), "bpm": float(bpm)})
        elif kind == "P":
            time, duration = map(float, fields)
            stops.append({"start_s": time, "duration_s": duration})
        elif kind == "N":
            index, beat, time, end, lane = fields
            note = {"id": int(index), "beat": rational(beat), "t": float(time),
                    "end": float(end), "lane": int(lane)}
            if not all(math.isfinite(note[k]) for k in ("t", "end")) or note["end"] < note["t"]:
                raise ValueError("invalid native note interval")
            if note["lane"] not in range(1, 9):
                raise ValueError("expected SP7 keys and scratch")
            notes.append(note)
        else:
            raise ValueError("unknown native source record")
    if metadata is None or metadata["judged_heads"] != len(notes):
        raise ValueError("native judged head count mismatch")
    if len({n["id"] for n in notes}) != len(notes):
        raise ValueError("duplicate native target ID")
    if any(a["t"] > b["t"] + 1e-9 for a, b in zip(notes, notes[1:])):
        raise ValueError("native timeline is unsorted")
    return metadata, notes, bpms, stops, raw


def hand_partition(rows, step, order, left_count):
    left = {int(k) for k in order[:left_count]}
    widths = Counter((len(r["keys"] & left), len(r["keys"] - left)) for r in rows)
    hands = {}
    for side in ("left", "right"):
        actions = [(r["beat"], r["keys"] & left if side == "left" else r["keys"] - left)
                   for r in rows]
        actions = [(b, keys) for b, keys in actions if keys]
        widths_by_hand = Counter(len(keys) for _, keys in actions)
        pairs = [(a, ka, b, kb) for (a, ka), (b, kb) in zip(actions, actions[1:]) if b-a == step]
        hands[side] = {
            "actions": len(actions),
            "grip_widths": dict(sorted(widths_by_hand.items())),
            "dominant_gap_pairs": len(pairs),
            "dominant_gap_grip_transitions": dict(sorted(Counter(
                f"{len(ka)}->{len(kb)}" for _, ka, _, kb in pairs).items())),
            "dominant_gap_same_lane_reinputs": sum(len(ka & kb) for _, ka, _, kb in pairs),
        }
    return {"left_original_lanes": sorted(left),
            "right_original_lanes": sorted(set(range(1, 8)) - left),
            "simultaneous_hand_widths": {f"{a}+{b}": n for (a, b), n in sorted(widths.items())},
            "hands": hands}


def selection_density(notes, bpms):
    """Reproduce v41::measure's two displayed densities from native note times."""
    changes = [(float(Fraction(r["beat"])), r["bpm"]) for r in bpms]
    if not changes or any(bpm <= 0 for _, bpm in changes):
        raise ValueError("density audit needs positive native tempo entries")
    occupied = sorted({math.floor(float(n["beat"]) + 1e-9) for n in notes})
    index, active = 0, 0.
    for beat in occupied:
        while index + 1 < len(changes) and changes[index + 1][0] <= beat:
            index += 1
        start = beat
        while index + 1 < len(changes) and changes[index + 1][0] < beat + 1:
            following = changes[index + 1][0]
            active += (following - start) * 60. / changes[index][1]
            start, index = following, index + 1
        active += (beat + 1. - start) * 60. / changes[index][1]
    duration = notes[-1]["t"] - notes[0]["t"]
    window = duration * .025 if duration > 1e-8 else active
    left, peak = 0, 0
    for i, n in enumerate(notes):
        while left < i and n["t"] - notes[left]["t"] >= window - 1e-10:
            left += 1
        peak = max(peak, i - left + 1)
    return {"occupied_quarter_beats": len(occupied), "active_seconds": active,
            "peak_window_seconds": window, "peak_heads_in_window": peak,
            "average": len(notes) / max(1e-9, active),
            "maximum": peak / max(1e-9, window),
            "method": "v41::measure: occupied quarter beats and 2.5 percent first-to-last span"}


def audit(chart, source, output, hand=None, bars=(12, 16, 64), expected_sha256=None):
    chart, source, output = (Path(p).resolve() for p in (chart, source, output))
    if output.is_relative_to(REPO):
        raise ValueError("passage-level audit output must stay outside the public repository")
    raw = chart.read_bytes()
    md5, sha = hashlib.md5(raw).hexdigest(), digest(raw)
    if chart.stem != md5:
        raise ValueError("chart filename and native decoder seed must match its MD5")
    if expected_sha256 and sha != expected_sha256:
        raise ValueError("source SHA-256 mismatch")
    meta, notes, bpms, stops, decoded = native(chart, source)
    starts = bar_clock(raw)
    by_beat = {}
    for n in notes:
        row = by_beat.setdefault(n["beat"], {"beat": n["beat"], "t": n["t"], "keys": set(), "scratch": False})
        if abs(row["t"] - n["t"]) > 2e-7:
            raise ValueError("one native beat has inconsistent real times")
        if n["lane"] <= 7:
            if n["lane"] in row["keys"]:
                raise ValueError("duplicate judged key at a native beat")
            row["keys"].add(n["lane"])
        else:
            row["scratch"] = True
    all_rows = [by_beat[b] for b in sorted(by_beat)]
    rows = [r for r in all_rows if r["keys"]]
    if len(rows) < 2:
        raise ValueError("need two native key rows for an interval audit")
    gap_rows = defaultdict(list)
    for a, b in zip(rows, rows[1:]):
        gap_rows[b["beat"] - a["beat"]].append((a, b))
    step = max(gap_rows, key=lambda g: (len(gap_rows[g]), -g))
    intervals = []
    for gap, pairs in sorted(gap_rows.items()):
        milliseconds = [(b["t"] - a["t"]) * 1000 for a, b in pairs]
        intervals.append({"beat_delta": str(gap), "pairs": len(pairs),
                          "minimum_ms": min(milliseconds), "mean_ms": sum(milliseconds) / len(milliseconds),
                          "maximum_ms": max(milliseconds),
                          "disjoint_pairs": sum(not (a["keys"] & b["keys"]) for a, b in pairs),
                          "shared_key_heads": sum(len(a["keys"] & b["keys"]) for a, b in pairs),
                          "width_transitions": dict(sorted(Counter(
                              f"{len(a['keys'])}->{len(b['keys'])}" for a, b in pairs).items()))})
    runs, first = [], 0
    for i in range(1, len(rows) + 1):
        if i < len(rows) and rows[i]["beat"] - rows[i-1]["beat"] == step:
            continue
        if i - first >= 8:
            run = rows[first:i]
            runs.append({"rows": len(run), "key_heads": sum(len(r["keys"]) for r in run),
                         "begin": location(run[0]["beat"], starts),
                         "end": location(run[-1]["beat"], starts),
                         "begin_s": run[0]["t"], "end_s": run[-1]["t"],
                         "widths": dict(sorted(Counter(len(r["keys"]) for r in run).items()))})
        first = i
    short_pairs = []
    for gap in sorted(g for g in gap_rows if g < step):
        for a, b in gap_rows[gap]:
            short_pairs.append({"beat_delta": str(gap), "milliseconds": 1000*(b["t"]-a["t"]),
                                "from": location(a["beat"], starts), "to": location(b["beat"], starts),
                                "from_keys": sorted(a["keys"]), "to_keys": sorted(b["keys"])})
    per_lane = defaultdict(list)
    for n in notes:
        if n["lane"] <= 7:
            per_lane[n["lane"]].append(n["t"])
    reinputs = [1000*(b-a) for times in per_lane.values() for a, b in zip(times, times[1:])]
    samples = []
    if starts is not None:
        for bar in bars:
            if bar < 0 or bar + 1 >= len(starts):
                continue
            part = [r for r in all_rows if starts[bar] <= r["beat"] < starts[bar+1]]
            samples.append({"measure": bar, "whole_measure_key_heads": sum(len(r["keys"]) for r in part),
                            "whole_measure_key_rows": sum(bool(r["keys"]) for r in part),
                            "sample_first_rows": [{"beat_in_measure": str(r["beat"]-starts[bar]),
                                                   "time_s": r["t"], "keys": sorted(r["keys"]),
                                                   "scratch": r["scratch"]} for r in part[:16]]})
    result = {
        "md5": md5, "sha256": sha, "source_bytes": len(raw),
        "decoder_binary_sha256": digest(source.read_bytes()), "native_dump_sha256": digest(decoded),
        "metadata": meta, "bpms": bpms, "stops": stops,
        "selection_density": selection_density(notes, bpms),
        "key_heads": sum(n["lane"] <= 7 for n in notes),
        "scratch_heads": sum(n["lane"] == 8 for n in notes),
        "held_heads": sum(n["end"] > n["t"] for n in notes),
        "first_head_s": notes[0]["t"], "last_head_s": notes[-1]["t"],
        "key_rows": len(rows), "key_row_widths": dict(sorted(Counter(len(r["keys"]) for r in rows).items())),
        "adjacent_key_row_pairs": len(rows)-1, "dominant_beat_gap": str(step),
        "intervals": intervals, "shorter_than_dominant_gap": short_pairs,
        "sixteenth_grid_offsets": dict(sorted((str(k), v) for k, v in Counter(
            r["beat"] % Fraction(1, 4) for r in rows).items())),
        "grid_offset_is_not_a_delay_label": True,
        "same_lane_minimum_ms": min(reinputs) if reinputs else None,
        "equal_dominant_gap_runs": sorted(runs, key=lambda r: -r["rows"]),
        "partitions": {f"{order}/{split}+{7-split}": hand_partition(rows, step, order, split)
                       for order in ORDERS for split in (3, 4)},
        "partition_scope": "key-only fixed hand boundaries, not inferred player fingering",
        "passage_samples": samples, "fit_count": 0,
    }
    if hand is not None:
        plan = [str(len(all_rows))] + [f"{r['t']:.17g} {sum(1 << (k-1) for k in r['keys'])} {int(r['scratch'])}"
                                            for r in all_rows]
        data = subprocess.check_output([str(Path(hand).resolve())], input="\n".join(plan)+"\n", text=True)
        result["s_hand_model"] = list(csv.DictReader(io.StringIO(data), delimiter="\t"))
        result["hand_binary_sha256"] = digest(Path(hand).read_bytes())
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    output.with_suffix(".native.txt").write_bytes(decoded)
    print(json.dumps({"md5": md5, "sha256": sha, "heads": len(notes),
                      "key_rows": len(rows), "dominant_gap": str(step),
                      "dominant_gap_pairs": len(gap_rows[step]),
                      "shorter_pairs": len(short_pairs), "fit_count": 0}, ensure_ascii=False))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("chart", type=Path)
    ap.add_argument("source", type=Path, help="native strategy/source executable")
    ap.add_argument("output", type=Path, help="private JSON report path")
    ap.add_argument("--hand", type=Path)
    ap.add_argument("--bars", type=int, nargs="*", default=[12, 16, 64])
    ap.add_argument("--expected-sha256")
    args = ap.parse_args()
    audit(args.chart, args.source, args.output, args.hand, args.bars, args.expected_sha256)
