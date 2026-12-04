"""현재 S 원본 시계와 전곡 jackroles 원장으로 동결된 네 마디의 타건과 다음 마디를 대조한다."""
import argparse
from bisect import bisect_left
from collections import Counter
import csv
import hashlib
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROLES = HERE.parents[2] / "radarlearn/jackroles"
sys.path.insert(0, str(ROLES / "sections"))
from match import decode
from scan import chart_path

FROZEN = "dc92a843850805e0f6afc1651f4b5ef9e869f195f748c2f0e64be7290f72c9a8"
TARGET = "e5b14c4dcd1df58a047ba33caa88663a"
KINDS = ("short_handoff", "chord_core", "long_anchor")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(*args):
    text = subprocess.check_output(args, text=True)
    return list(csv.DictReader(StringIO(text), delimiter="\t"))


def analyze(root, clock, ledger, frozen_features, chart, bars):
    path = chart_path(root, chart)
    if hashlib.md5(path.read_bytes()).hexdigest() != chart:
        raise ValueError("원본 MD5 불일치")
    data = decode(path, clock)
    beats = data["order"]
    times = [data["times"][b] for b in beats]
    keys = [data["keys"][b] for b in beats]
    events = records(ledger, "--events-range", "0", str(times[-1]-times[0]+1), "1", path)
    whole, = records(ledger, "--chart", "1", path)
    reference = frozen_features[chart]
    for field in (*KINDS, "short_events", "chord_events", "anchor_events"):
        if abs(float(whole[field])-float(reference[field])) > 1e-10:
            raise ValueError(("원곡 v2 원본·설정 불일치", field))

    at_row = [[] for _ in beats]
    for event in events:
        rows = [int(s)-1 for s in event["hit_rows"].split(",")]
        judged = [float(s)+times[0] for s in event["hit_times_s"].split(",")]
        if any(abs(t-times[i])>2e-6 for i,t in zip(rows,judged,strict=True)):
            raise ValueError("원장과 원본 S 시계 불일치")
        at_row[rows[-1]].append(event)

    gaps = [[] for _ in beats]
    last = {}
    for i, grip in enumerate(keys):
        for k in sorted(grip):
            if k in last:
                prev = last[k]
                gaps[i].append((k, times[i]-times[prev], i-prev-1))
            last[k] = i

    # 160 BPM의 8분음표(187.5ms) 이내에 동일 레인으로 되돌아온 물리 묶음.
    # 중간에 친 타 레인을 허용하므로 그 자체로 짤연타/축연타라는 판정은 아니다.
    groups = [[] for _ in beats]
    for lane in range(1,8):
        chain = []
        for i in (j for j,grip in enumerate(keys) if lane in grip):
            if chain and times[i]-times[chain[-1]] > .1875+1e-8:
                if len(chain)>=2:
                    groups[chain[-1]].append(len(chain))
                chain = []
            chain.append(i)
        if len(chain)>=2:
            groups[chain[-1]].append(len(chain))

    def section(start, count):
        lo, hi = (bisect_left(beats, data["beats"][bar]) for bar in (start, start+count))
        grips = keys[lo:hi]
        hits = [e for row in at_row[lo:hi] for e in row]
        onsets = [i for i in range(lo,hi) if i and keys[i]&keys[i-1]]
        durations = {}
        for duration in (93.75, 125., 150., 187.5, 250.):
            eligible = [item for row in gaps[lo:hi] for item in row if 1000*item[1] <= duration+1e-5]
            durations[str(duration)] = {
                "count":len(eligible), "with_intervening_key_rows":sum(n>0 for k,t,n in eligible),
                "per_lane":[sum(k==lane for k,t,n in eligible) for lane in range(1,8)]}
        def ordered(t):return round(t,7)
        completed = [length for group in groups[lo:hi] for length in group]
        return {
            "completed_same_lane_187_5ms":[sum(n==2 for n in completed),sum(n==3 for n in completed),
                                           sum(n>=4 for n in completed)],
            "first_bar":start, "bars":count, "time_s":[ordered(data["seconds"](data["beats"][i])) for i in (start,start+count)],
            "key_heads":sum(map(len,grips)), "key_rows":len(grips),
            "grip_sizes":[sum(len(g)==n for g in grips) for n in range(1,8)],
            "adjacent_overlap_rows":len(onsets),
            "same_lane_return_ms":durations,
            "roles":dict(Counter(e["event"] for e in hits)),
            "short":[{"from":e["from_lanes"],"to":e["to_lanes"],
                      "time_s":[ordered(float(t)+times[0]) for t in e["hit_times_s"].split(",")]} for e in hits if e["event"]=="short_handoff"],
        }

    return {
        "chart_sha256":digest(path), "clock":data["profile"], "first_key_s":times[0], "parts":{
            name:{"four_bars":section(b,4), "each_bar":[section(i,1) for i in range(b,b+4)],
                  "next_bar":section(b+4,1), "following_four_bars":section(b+4,4)} for name,b in bars.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("out", type=Path, help="비공개 결과 JSON")
    parser.add_argument("--clock", type=Path)
    parser.add_argument("--ledger", type=Path)
    args = parser.parse_args()
    p = args.private.resolve()
    prior = p/"passage-blind-20261204"
    frozen_file = prior/"frozen.json"
    if digest(frozen_file)!=FROZEN:
        raise ValueError("제시 전 동결 지문 불일치")
    frozen = json.loads(frozen_file.read_bytes())
    for name in ("pool.json","ranked.json"):
        if digest(prior/name) != frozen["sources"][name]:
            raise ValueError(("후보군 입력 지문 불일치", name))
    pool = json.loads((prior/"pool.json").read_bytes())
    ranked = json.loads((prior/"ranked.json").read_bytes())["phase"]
    target, = (q for q in frozen["pairs"] if q["md5"]==TARGET)
    pairs={TARGET:{k:v["bar"] for k,v in target["regions"].items()}}
    # 같은 원곡의 두 구간 타수가 정확히 같은 나머지 phase 후보 전부.
    for q in ranked:
        if q["md"]!=TARGET and q["a"]["heads"]==q["b"]["heads"]:
            pairs[q["md"]]={k:q[k.lower()]["bar"] for k in ("A","B")}
    if len(pairs)!=3 or len({pool[k]["family"] for k in pairs})!=3:
        raise ValueError("동결 개발 원곡·수량 불일치")
    old = p/"jackroles-sections-20261204"
    clock = args.clock or old/"clock"
    ledger = args.ledger or old/"context/extract"
    features = p/"jackroles-20261204/v2/features.tsv"
    if digest(features)!="b5c25db320974da46182fdece4497d476d7e80d4befdb0d19dae03178e53b2d2":
        raise ValueError("원곡 특성표 지문 불일치")
    with features.open() as f:
        table = {r["md5"]:r for r in csv.DictReader(f,delimiter="\t") if r["md5"] in pairs}
    output = {chart:analyze(p,clock,ledger,table,chart,bars) for chart,bars in pairs.items()}
    if output[TARGET]["chart_sha256"] != target["source_sha256"]:
        raise ValueError("선정한 원본과 다름")
    for name,part in output[TARGET]["parts"].items():
        section=part["four_bars"]
        saved=target["regions"][name]
        if (section["key_heads"],section["key_rows"],part["following_four_bars"]["key_heads"]) != (saved["heads"],saved["rows"],saved["following4_heads"]):
            raise ValueError("선정 전 기준과 불일치")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
