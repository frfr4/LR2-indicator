"""원본 MD5만 받아 구간별 건반 동작·고정 배치·휴식 후 같은 레인 재타를 조사한다."""
import argparse
import bisect
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import subprocess

AXES = "NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN".split()
COSTS = "rate return separate pivot turn chord skew wheel effort endurance".split()
LIMITS = (50, 75, 100, 125, 150)
COUNT = int.bit_count


def decode(exe, chart):
    md5 = chart.stem
    if hashlib.md5(chart.read_bytes()).hexdigest() != md5:
        raise ValueError("MD5 불일치")
    data = subprocess.run([exe, chart], check=True, capture_output=True, text=True).stdout
    edges, axes, layouts = [], {}, {}
    total = None
    for row in csv.reader(io.StringIO(data), delimiter="\t"):
        if row[0] == "chart":
            assert row[1] == md5
            total = float(row[2])
        elif row[0] == "edge":
            edges.append((float(row[1]), *map(int, row[2:])))
        elif row[0] == "axis":
            axes[row[1]] = dict(zip(AXES, map(float, row[2:]), strict=True))
        elif row[0] == "hand":
            layouts[row[1], row[2]] = (list(map(int, row[3:10])),
                                        dict(zip(COSTS, map(float, row[10:]), strict=True)))
        else:
            raise ValueError(row[0])
    assert total is not None and edges and len(axes) == 6 and len(layouts) == 12
    return total, edges, axes, layouts


def segments(edges):
    active = [(t, mask) for t, mask, *_ in edges if mask]
    first, last = active[0][0], active[-1][0]
    if last <= first:
        raise ValueError("시간을 등분할 입력이 부족합니다")
    spans = [(first + (last-first)*i/4, first + (last-first)*(i+1)/4) for i in range(4)]
    bins = [dict(start=a, end=b, key_heads=0, scratch_heads=0, chord_rows=0,
                 multi_finger_restrikes=0, adjacent_key_rows_sharing_lane=0,
                 fast_lane_returns={str(ms): 0 for ms in LIMITS}) for a, b in spans]
    bin_edges = [b for _, b in spans[:-1]]
    prev_mask = 0
    last_lane = [None]*7
    for t, mask in active:
        row = bins[bisect.bisect_right(bin_edges, t)]
        keys = mask & 127
        row["scratch_heads"] += int(bool(mask & 128))
        row["key_heads"] += COUNT(keys)
        row["chord_rows"] += COUNT(keys) >= 2
        if keys:
            row["adjacent_key_rows_sharing_lane"] += bool(keys & prev_mask)
            row["multi_finger_restrikes"] += COUNT(keys & prev_mask) >= 2
            prev_mask = keys
        for i in range(7):
            if keys >> i & 1:
                if last_lane[i] is not None:
                    for ms in LIMITS:
                        row["fast_lane_returns"][str(ms)] += (t-last_lane[i])*1000 <= ms+1e-6
                last_lane[i] = t
    for row in bins:
        row["key_heads_per_s"] = row["key_heads"]/(row["end"]-row["start"])
    return bins, bin_edges


def hand_changes(edges, digits, bin_edges):
    # 이전에 실제로 그 손을 쓴 행과 현재 행을 비교한다. 손이 쉬는 동안의 다른 손 입력은 건너뛴다.
    counters = [dict(chord_on_one_hand=0, cross_hand_chord=0, one_hand_3plus=0,
                     exchange=0, exchange_while_pivot=0, finger_adjacent_exchange=0) for _ in range(4)]
    prev = [0, 0]
    for t, mask, *_ in edges:
        keys = mask & 127
        if not keys:
            continue
        grip = 0
        for lane, digit in enumerate(digits):
            if keys & (1 << lane):
                grip |= digit
        hands = (grip & 15, grip >> 4)
        row = counters[bisect.bisect_right(bin_edges, t)]
        row["chord_on_one_hand"] += COUNT(keys) >= 2 and not all(hands)
        row["cross_hand_chord"] += all(hands)
        row["one_hand_3plus"] += any(COUNT(h) >= 3 for h in hands)
        for side, h in enumerate(hands):
            if not h:
                continue
            before = prev[side]
            added, removed = h & ~before, before & ~h
            if added and removed:
                row["exchange"] += 1
                row["exchange_while_pivot"] += bool(h & before)
                row["finger_adjacent_exchange"] += bool(added & ((removed << 1) | (removed >> 1)))
            prev[side] = h
    return counters


def local_sequences(edges, digits, bin_edges):
    # 같은 개수의 실제 건반 입력 행을 거친 구절을 전수 비교한다. 시작 행의 입력은 분자에서 뺀다.
    times = []
    totals = [0, 0]
    sums = []
    prior = [0, 0]
    for t, head, *_ in edges:
        keys = head & 127
        if not keys:
            continue
        grip = 0
        for i, digit in enumerate(digits):
            if keys & (1 << i):
                grip |= digit
        totals[0] += COUNT(keys)
        for side, hand in enumerate((grip & 15, grip >> 4)):
            if hand:
                before = prior[side]
                totals[1] += bool(hand & before and hand & ~before and before & ~hand)
                prior[side] = hand
        times.append(t)
        sums.append(totals[:])
    outputs = {}
    for width in (16, 32, 64):
        rows = [dict() for _ in range(4)]
        for hi in range(width, len(times)):
            lo = hi-width
            quartile = bisect.bisect_right(bin_edges, times[hi])
            if bisect.bisect_right(bin_edges, times[lo]) != quartile:
                continue
            span = times[hi] - times[lo]
            keys, pivots = [b-a for a,b in zip(sums[lo], sums[hi])]
            values = dict(start=times[lo], end=times[hi], key_heads=keys, pivot_exchanges=pivots,
                          keys_per_s=keys/span, pivot_exchanges_per_s=pivots/span)
            for field in ("keys_per_s", "pivot_exchanges_per_s"):
                old = rows[quartile].get(field)
                if old is None or values[field] > old[field]:
                    rows[quartile][field] = values
        outputs[str(width)] = rows
    return outputs


def onset_runs(times, maximum):
    i = 0
    for j in range(1, len(times) + 1):
        if j == len(times) or times[j]-times[j-1] > maximum + 1e-9:
            if j-i >= 2:
                yield i, j
            i = j


def restful(edges, layouts):
    times = [[t for t, mask, *_ in edges if mask & 1 << lane] for lane in range(7)]
    hold = {t: held for t, _, _, _, held in edges}
    hand_masks = {}
    for (order, device), (digits, _) in layouts.items():
        if device == "keyboard":
            right = sum(1 << i for i, d in enumerate(digits) if d > 15)
            hand_masks[order] = (255 ^ right, right)
    masks = {255, *(1 << i for i in range(7)), *(m for sides in hand_masks.values() for m in sides)}
    touches = {m: [t for t, head, _, release, _ in edges if (head | release) & m] for m in masks}

    def silence(t, mask):
        if hold[t] & mask:
            return 0.
        pos = bisect.bisect_left(touches[mask], t)
        return t-touches[mask][pos-1] if pos else None

    result = {}
    for limit in LIMITS:
        runs = []
        for lane, onset in enumerate(times):
            for i, j in onset_runs(onset, limit/1000):
                t = onset[i]
                m = 1 << lane
                hands = {order: silence(t, left if m & left else right)
                         for order, (left,right) in hand_masks.items()}
                steps = [b-a for a,b in zip(onset[i:j-1], onset[i+1:j])]
                runs.append(dict(lane=lane+1, start=t, end=onset[j-1], heads=j-i,
                                 median_step=statistics.median(steps), min_step=min(steps),
                                 lane_quiet=silence(t, m), chart_quiet=silence(t, 255), hand_quiet=hands))
        summaries = {}
        for length in (2, 3, 4):
            keep = [r for r in runs if r["heads"] >= length]
            history = [r for r in keep if r["lane_quiet"] is not None and r["chart_quiet"] is not None]
            gaps = [r["median_step"] for r in keep]
            stats = {
                "runs": len(keep), "with_prior_lane_and_chart": len(history),
                "median_of_run_median_steps": statistics.median(gaps) if gaps else None,
                "longest_heads": max((r["heads"] for r in keep), default=0),
            }
            for pause in (.25, .5, 1.):
                after = [r for r in history if r["lane_quiet"] >= pause-1e-9]
                stats[str(pause)] = {
                    "lane_rest": len(after),
                    "whole_chart_rest": sum(r["chart_quiet"] >= pause-1e-9 for r in after),
                    "hand_rest_by_layout": {order: sum(
                        r["hand_quiet"][order] is not None and r["hand_quiet"][order] >= pause-1e-9
                        for r in after) for order in hand_masks},
                }
            summaries[str(length)] = stats
        examples = [r for r in runs if r["heads"] >= 3 and r["lane_quiet"] is not None and r["chart_quiet"] is not None]
        examples.sort(key=lambda r: (-(r["lane_quiet"]-r["chart_quiet"]), r["start"], r["lane"]))
        result[str(limit)] = dict(by_minimum_heads=summaries, examples_largest_lane_minus_chart_silence=examples[:4])
    return result


def run(a, md5):
    if len(md5) != 32 or any(c not in "0123456789abcdef" for c in md5):
        raise ValueError("소문자 MD5가 필요합니다")
    path = a.charts/(md5+".bms")
    total, edges, axis, layouts = decode(a.exe, path)
    phase, bin_edges = segments(edges)
    layout = {order: {"s_axes": scores} for order, scores in axis.items()}
    for (order,dev), (digits,costs) in layouts.items():
        layout[order][dev] = {"s_fourth_moment": costs, "changes_by_quarter": hand_changes(edges, digits, bin_edges)}
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    return {"md5": md5, "chart_sha256": digest(path), "native_sha256": digest(a.exe),
            "analysis_sha256": digest(Path(__file__)), "decoded_total": total,
            "judged_ln_heads": sum(COUNT(s) for _,_,s,_,_ in edges), "quarters": phase,
            "layouts": layout,
            "local_sequences_original_keyboard": local_sequences(edges, layouts["1234567", "keyboard"][0], bin_edges),
            "same_lane_runs_ms": restful(edges, layouts)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("exe", type=Path)
    ap.add_argument("charts", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("md5", nargs="+")
    args = ap.parse_args()
    os.umask(0o077)
    args.out.mkdir(parents=True, exist_ok=True)
    for md5 in args.md5:
        result = run(args, md5)
        (args.out/(md5+".json")).write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
