"""PAPARAZZI 한 차분의 제시 마디와 다음 네 마디에서 실제 누름과 시간창 기하를 검사한다."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "radarlearn/jackroles/sections"))
from match import decode


MD5 = "7dadc443b149a5f33d8e595dd94b66ec"
SHA = "8da551e6576d68aa7e6117838f058e1d439cbafa28ba52784504c6b95add9067"
BPM = 175
LANES = {b"11":1, b"12":2, b"13":3, b"14":4, b"15":5, b"18":6, b"19":7, b"16":8}
RANGES = {"A":(10,13), "B":(32,35), "B_repeat":(32,34), "following":(36,39)}


def chart_rows(path, clock):
    data = path.read_bytes()
    if hashlib.md5(data).hexdigest() != MD5 or hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("원본 체크섬 불일치")
    timeline = decode(path, clock)
    by_beat = defaultdict(int)
    for raw in data.splitlines():
        match = re.fullmatch(rb"#(\d{3})(\w{2}):([A-Za-z0-9]+)\s*", raw)
        if not match or match[2] not in LANES:
            continue
        bar, lane, cells = int(match[1]), LANES[match[2]], match[3]
        if len(cells) % 2:
            raise ValueError("홀수 길이 음표 행")
        for i in range(0,len(cells),2):
            if cells[i:i+2] != b"00":
                beat = bar*4 + Fraction(4*i,len(cells))
                by_beat[beat] |= 1 << (lane-1)
    exact = {(beat, lane) for beat, mask in by_beat.items()
             for lane in range(1,9) if mask & (1 << (lane-1))}
    observed = set()
    max_error = 0.
    for beat, time, end, lane in timeline["notes"]:
        exact_beat = Fraction(beat).limit_denominator(10000)
        max_error = max(max_error, abs(float(exact_beat)*60/BPM-time))
        if (exact_beat,int(lane)) not in exact or time != end:
            raise ValueError("원본 레인·박자 또는 일반 노트 일치 실패")
        observed.add((exact_beat,int(lane)))
    assert len(timeline["notes"]) == len(exact) and observed == exact
    assert timeline["profile"]["nonstandard_bar_lengths"] == 0 and timeline["profile"]["bpm_changes"] == 0
    assert not timeline["profile"]["stops"] and max_error < 1e-8
    assert b"#RANK 2" in data.splitlines() and b"#BPM 175" in data.splitlines()
    return sorted(by_beat.items()), dict(chart_heads=len(exact), max_clock_error_us=round(max_error*1e6,9))


def fewest_groups(keys,half_window,lane_unique):
    """연속 건반행을 묶는다. 한 묶음 안에서 모든 행을 같은 절대 시각에 누를 수 있어야 한다."""
    # Each row is a quarter-note beat (Fraction); the game judgement width here is in ms.
    max_span = Fraction(2*half_window*BPM,60000)
    best = [0] + [len(keys)+1]*len(keys)
    for i in range(len(keys)):
        used = 0
        for j in range(i,len(keys)):
            beat,mask = keys[j]
            if beat-keys[i][0] > max_span or (lane_unique and used & mask):
                break
            used |= mask
            best[j+1] = min(best[j+1],best[i]+1)
    return best[-1]


def to_ms(delta):
    return round(float(delta)*60000/BPM,3)


def measure(rows,lo,hi):
    section = [(beat,mask) for beat,mask in rows if 4*lo <= beat < 4*(hi+1)]
    keys = [(beat,mask & 127) for beat,mask in section if mask & 127]
    intervals = Counter()
    adjacent = Counter()
    per_lane = [Counter() for _ in range(7)]
    seen = {}
    longest = [0]*7
    run = [0]*7
    distinct_under75 = 0
    for i,(beat,mask) in enumerate(keys):
        if i:
            prev,other = keys[i-1]
            ms = to_ms(beat-prev)
            intervals[ms] += 1
            adjacent[ms] += (mask & other).bit_count()
            if not mask & other and ms <= 75:
                distinct_under75 += 1
        for lane in range(7):
            if mask & (1<<lane):
                if lane in seen:
                    per_lane[lane][to_ms(beat-seen[lane])] += 1
                seen[lane] = beat
                run[lane] += 1
                longest[lane] = max(longest[lane],run[lane])
            else:
                run[lane] = 0
    combined = sum(per_lane,Counter())
    def hist(counts):
        return {str(k):v for k,v in sorted(counts.items()) if v}
    groups = {str(w):{"time_only":fewest_groups(keys,w,False),
                       "distinct_keys":fewest_groups(keys,w,True)} for w in (18,40,100)}
    return dict(begin_s=round(lo*4*60/BPM,6),end_s=round((hi+1)*4*60/BPM,6),
                key_heads=sum(mask.bit_count() for _,mask in keys), rows=len(keys),
                scratches=sum(bool(mask&128) for _,mask in section),
                inter_row_ms=hist(intervals), adjacent_repeated_heads_ms=hist(adjacent),
                inter_row_disjoint_le75ms=distinct_under75,
                same_lane_min_ms=min(combined) if combined else None,
                same_lane_le100_by_lane=[sum(n for ms,n in h.items() if ms<=100) for h in per_lane],
                same_lane_le200_ms=hist({ms:n for ms,n in combined.items() if ms<=200}),
                longest_direct_by_lane=longest, minimum_simultaneous_groups=groups)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("chart",type=Path)
    ap.add_argument("clock",type=Path)
    args=ap.parse_args()
    rows,check=chart_rows(args.chart,args.clock)
    spans={k:measure(rows,*span) for k,span in RANGES.items()}
    bars={i:measure(rows,i,i) for i in (*range(10,14),*range(32,40))}
    for span,(lo,hi) in RANGES.items():
        for metric in ("key_heads","rows","scratches"):
            assert spans[span][metric] == sum(bars[b][metric] for b in range(lo,hi+1))
    assert [(spans[t]["key_heads"],spans[t]["rows"],spans[t]["scratches"]) for t in ("A","B")] == [(89,64,1),(89,60,0)]
    assert all(fewest_groups([(Fraction(0),1),(Fraction(1,4),m)],100,True) == n
               for m,n in ((2,1),(1,2)))
    assert fewest_groups([(Fraction(0),1),(Fraction(1,4),2)],40,True) == 2
    assert fewest_groups([(Fraction(0),1),(Fraction(1,2),2),(Fraction(1),4)],100,True) == 2
    print(json.dumps(dict(md5=MD5,sha256=SHA,bpm=BPM,rank=2,crosscheck=check,
                          sections=spans,bars=bars),ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
