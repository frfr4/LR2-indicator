"""8분 정박 한 번으로 한 칸의 건반을 모으는 규칙을 응답 전 선정한 네 마디들에 적용한다."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import floor
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "radarlearn/jackroles/sections"))
from match import decode
from scan import chart_path


def checked(path, sha256):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"동결 입력 지문 불일치 {path.name}")
    return json.loads(data)


def measure(chart, region):
    start = chart["beats"][region["bar"]]
    end = chart["beats"][region["to"] + 1]
    groups = defaultdict(list)
    if any(lane <= 7 and beat < end and release > max(t, region["sec"]) + 1e-7
           for beat, t, release, lane in chart["notes"]):
        return None
    for beat in chart["order"]:
        if start <= beat < end:
            slot = floor((beat - start) * 2 + 1e-8)
            groups[slot].append((beat, chart["keys"][beat]))
    heads = sum(len(keys) for rows in groups.values() for _, keys in rows)
    if heads != region["heads"]:
        raise ValueError("동결 건반 타수 불일치")
    collisions = 0
    largest_grip = 0
    once_per_eighth = []
    midpoint = []
    for slot, rows in sorted(groups.items()):
        anchor = start + slot / 2
        start_time = chart["seconds"](anchor)
        center_time = chart["seconds"](anchor + 0.125)
        lanes = Counter(lane for _, keys in rows for lane in keys)
        largest_grip = max(largest_grip, len(lanes))
        collisions += sum(n - 1 for n in lanes.values())
        for beat, keys in rows:
            t = chart["times"][beat]
            once_per_eighth.extend([abs(t - start_time) * 1000] * len(keys))
            midpoint.extend([abs(t - center_time) * 1000] * len(keys))
    return dict(heads=heads, grid_presses=len(groups), largest_grip=largest_grip,
                repeated_in_cell=collisions, downbeat_max_ms=round(max(once_per_eighth),6),
                midpoint_max_ms=round(max(midpoint),6),
                downbeat_ok=(collisions == 0 and max(once_per_eighth) <= 100+1e-6),
                midpoint_ok=(collisions == 0 and max(midpoint) <= 100+1e-6))


def run(private, clock):
    blind = private / "passage-blind-20261204"
    pairs = checked(blind / "ranked.json",
                    "a732c86edb30ec421e382d164698e2ee5a5aeb3fc0b510b34274c20b334d2c4e")["repeat"]
    frozen = checked(blind / "frozen.json",
                     "dc92a843850805e0f6afc1651f4b5ef9e869f195f748c2f0e64be7290f72c9a8")["pairs"]
    pool = checked(blind / "pool.json",
                   "8cc3ad83e54785cb746f3d10fb5962e4b1937b1f892854415c62dc5ab1ac9281")
    excluded = {pool[row["md5"]]["family"] for row in frozen}
    totals = Counter()
    kept = set()
    select = Counter()
    example = {}
    for pair in sorted(pairs, key=lambda p: p["md"]):
        md = pair["md"]
        is_example = md == frozen[0]["md5"]
        if not is_example and (pair["family"] in excluded or pair["family"] in kept):
            continue
        path = chart_path(private, md)
        data = path.read_bytes()
        if hashlib.md5(data).hexdigest() != md:
            raise ValueError("원본 MD5 불일치")
        if not re.search(rb"(?im)^\s*#RANK\s+2\s*$", data):
            continue
        chart = decode(path, clock)
        profile = chart["profile"]
        if profile["bpm_changes"] or profile["stops"] or profile["nonstandard_bar_lengths"]:
            continue
        first, second = [measure(chart, pair[k]) for k in ("a", "b")]
        if first is None or second is None:
            continue
        if is_example:
            if [pair[key]["bar"] for key in ("a","b")] != [frozen[0]["regions"][key]["bar"] for key in ("A","B")]:
                raise ValueError("예시 A/B 순서 불일치")
            example = dict(A=first, B=second)
            continue
        kept.add(pair["family"])
        for row in (first,second):
            totals["windows"] += 1
            totals["with_lane_collision"] += int(row["repeated_in_cell"] > 0)
            totals["downbeat_ok"] += int(row["downbeat_ok"])
            totals["midpoint_ok"] += int(row["midpoint_ok"])
        for key in ("downbeat_ok","midpoint_ok"):
            select[f"{key}_in_{int(first[key])+int(second[key])}_sections"] += 1
    if not example or not kept or totals["windows"] != 2*len(kept):
        raise ValueError("대상 또는 독립 원곡 비교 분모 오류")
    return dict(prefrozen_charts=len(pairs), prefrozen_families=len({p["family"] for p in pairs}),
                comparison_families=len(kept), comparison_sections=dict(totals),
                comparison_pairs=dict(sorted(select.items())), target=example)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("clock", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.private.resolve(), args.clock.resolve()), indent=2))
