"""세 차분의 같은 구간에서 93.75ms 이내 인접 건반행의 공통 레인과 양끝 그립을 읽는다."""
import argparse
from bisect import bisect_left
import hashlib
import json
from pathlib import Path

from audit import chart_path, decode, digest


AUDIT_SHA256 = "d799581782d03670c0c05ea88f761172a2faa52457e00531f062334a7a525570"
MAX_GAP_S = 0.09375
TOLERANCE_S = 1e-8


def grips(data, section):
    start = section["first_bar"]
    end = start + section["bars"]
    order = data["order"]
    lo, hi = (bisect_left(order, data["beats"][bar]) for bar in (start, end))
    events = []
    # 두 번째 입력이 구간 안에 들어오면 구간 바로 전 입력도 보존한다.
    for i in range(max(lo, 1), hi):
        earlier, later = order[i-1:i+1]
        t0, t1 = (data["times"][b] for b in (earlier, later))
        before, after = (data["keys"][b] for b in (earlier, later))
        common = before & after
        if not common or t1-t0 > MAX_GAP_S+TOLERANCE_S:
            continue
        events.append({
            "first_s": t0, "second_s": t1, "gap_ms": (t1-t0)*1000,
            "before": sorted(before), "after": sorted(after), "returned": sorted(common),
            "released_keys": sorted(before-after), "new_keys": sorted(after-before),
        })
    counts = section["same_lane_return_ms"]["93.75"]
    if sum(len(e["returned"]) for e in events) != counts["count"]-counts["with_intervening_key_rows"]:
        raise ValueError("동결 레인별 재입력 총계와 원장 불일치")
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("audit_json", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--clock", type=Path)
    args = parser.parse_args()
    if digest(args.audit_json) != AUDIT_SHA256:
        raise ValueError("이전 원곡·구간 측정 지문 불일치")
    summary = json.loads(args.audit_json.read_bytes())
    clock = args.clock or args.private/"jackroles-sections-20261204/clock"
    output = {}
    for md, chart in summary.items():
        path = chart_path(args.private, md)
        if hashlib.md5(path.read_bytes()).hexdigest()!=md or digest(path)!=chart["chart_sha256"]:
            raise ValueError("원본 MD5 또는 SHA256 불일치")
        data = decode(path, clock)
        output[md] = {k:grips(data,p["four_bars"]) for k,p in chart["parts"].items()}
    args.out.write_text(json.dumps(output, indent=2)+"\n")


if __name__ == "__main__":
    main()
