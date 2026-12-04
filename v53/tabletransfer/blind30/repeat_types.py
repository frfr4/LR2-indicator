"""실측 건반 시각에서 같은 레인 재입력과 그때의 그립 변화를 구분한다."""
import argparse
import bisect
import json
import os
from pathlib import Path

from motion import decode, hand_changes, onset_runs, segments


def row_comparison(before, after):
    if before == after:
        return "same_single" if after.bit_count() == 1 else "same_chord"
    if min(before.bit_count(), after.bit_count()) > 1:
        return "changed_chord_to_chord"
    return "single_to_chord_or_reverse"


def repetition(keys, edges, steps_ms):
    times = [[] for _ in range(7)]
    for t, mask in keys:
        for lane in range(7):
            if mask & (1 << lane):
                times[lane].append(t)
    out = {}
    for ms in steps_ms:
        limit = ms / 1000
        counts = dict.fromkeys(("same_single", "same_chord", "single_to_chord_or_reverse",
                                "changed_chord_to_chord"), 0)
        for (previous_t, before), (t, after) in zip(keys, keys[1:]):
            if before & after and t - previous_t <= limit + 1e-9:
                counts[row_comparison(before, after)] += 1
        returns = [0] * 4
        runs = []
        for lane, onsets in enumerate(times):
            for last, t in zip(onsets, onsets[1:]):
                if t - last <= limit + 1e-9:
                    returns[bisect.bisect_right(edges, t)] += 1
            for start, stop in onset_runs(onsets, limit):
                if stop - start >= 3:
                    runs.append((stop - start, lane + 1, onsets[start], onsets[stop-1]))
        longest = max((r[0] for r in runs), default=0)
        out[str(ms)] = dict(adjacent_shared_key_row_transitions=sum(counts.values()),
                            adjacent_transition_types=counts, lane_returns_by_quarter=returns,
                            lane_returns=sum(returns), runs_3plus=len(runs), max_run_heads=longest,
                            first_longest_run=min((r for r in runs if r[0]==longest),
                                                  key=lambda r:(r[2],r[1]), default=None))
    return out


def measure(exe, chart, steps_ms):
    _, raw, scores, hands = decode(exe, chart)
    _, quarters = segments(raw)
    keys = [(t,mask & 127) for t,mask,*_ in raw if mask & 127]
    different_grips = [(before, after) for (_,before),(_,after) in zip(keys,keys[1:])
                       if before != after and min(before.bit_count(),after.bit_count()) >= 2]
    hand_totals = {}
    for (order, device), (digits, _) in hands.items():
        rows = hand_changes(raw, digits, quarters)
        hand_totals.setdefault(order,{})[device] = {
            name:sum(row[name] for row in rows) for name in ("exchange","exchange_while_pivot")}
    return dict(md5=chart.stem, key_rows=len(keys), key_heads=sum(mask.bit_count() for _,mask in keys),
                chord_rows=sum(mask.bit_count()>=2 for _,mask in keys),
                changed_chord_pairs=len(different_grips),
                shared_lane_changed_chord_pairs=sum(bool(a & b) for a,b in different_grips),
                quarter_boundaries_seconds=quarters, hand_events=hand_totals, scores=scores,
                thresholds_ms=repetition(keys,quarters,steps_ms))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("extractor",type=Path)
    ap.add_argument("charts",type=Path)
    ap.add_argument("private_output",type=Path)
    ap.add_argument("md5",nargs="+")
    ap.add_argument("--steps-ms",type=int,nargs="+",default=[100,125,150])
    a=ap.parse_args()
    if a.private_output.resolve().is_relative_to(Path(__file__).resolve().parents[3]):
        ap.error("저장소 밖의 결과 폴더를 지정하세요")
    if any(x<=0 for x in a.steps_ms):
        ap.error("양의 밀리초 단위 간격이 필요합니다")
    os.umask(0o077)
    a.private_output.mkdir(parents=True,exist_ok=True)
    for key in a.md5:
        if len(key)!=32 or set(key)-set("0123456789abcdef"):
            ap.error("소문자 MD5가 필요합니다")
        report=measure(a.extractor,a.charts/(key+".bms"),a.steps_ms)
        path=a.private_output/(key+".json")
        partial=path.with_suffix(".part")
        partial.write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
        partial.replace(path)


if __name__=="__main__":
    main()
