"""지정한 구절에서 끝나는 동작을 실제 건반행과 맞춰 공개 집계로 출력한다."""
import argparse
from collections import Counter
import json
from pathlib import Path

from ranges import HERE, RANGES, inspect, prior

ROLES = {"short_handoff": "short_events", "chord_core": "chord_events", "long_anchor": "anchor_events"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("binary", type=Path)
    args = parser.parse_args()
    charts = json.loads((HERE / "cases.json").read_bytes())["charts"]
    result = []
    # 25번에서 재입력 간격이 같은 짤연타·긴 축의 두 구절도 함께 비교한다.
    for number, lo, hi in [*RANGES, (25, 76.333333, 76.750000)]:
        chart = prior.chart_path(args.private, charts[str(number)]["md5"])
        section = inspect(args.private, args.binary, chart, lo, hi, events=True)
        context = section["original_context"]
        counts = Counter(event["role"] for event in section["events"])
        if {key: counts[role] for role, key in ROLES.items()} != context["counts"]:
            raise ValueError("사건 원장과 구간 검출 횟수가 다릅니다")
        crossing = [event for event in section["events"] if event["starts_before_range"]]
        counts_crossing = Counter(event["role"] for event in crossing)
        crossing_lanes = Counter(event["common_lanes"] for event in crossing if event["role"] == "long_anchor")
        transfers = Counter(
            (e["from_lanes"], e["to_lanes"]) for e in section["events"]
            if e["role"] == "short_handoff" and not e["starts_before_range"]
        )
        summary = dict(number=number, timeline_s=section["timeline_s"], rows=section["rows"], **context,
                       starts_before_range={r: counts_crossing[r] for r in ROLES},
                       crossing_anchors_by_lane=dict(sorted(crossing_lanes.items())),
                       cropped_counts=section["counts"])
        if number in (22, 25):
            summary["within_range_transfers"] = {f"{a}>{b}": n for (a, b), n in transfers.items()}
        result.append(summary)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
