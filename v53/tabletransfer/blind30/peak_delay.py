"""지정한 원본 MD5에서 행 수별 전곡·국소 축 차이와 선택 기준별 앞뒤 구절을 확인한다."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json
import os
import statistics
import subprocess

AXES = "NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN".split()


def delta(axes):
    lead = max(axes, key=axes.get)
    return dict(scores=axes, lead=lead, delay_minus_notes=axes["DELAY"]-axes["NOTES"],
                delay_minus_jack=axes["DELAY"]-axes["JACK"], delay_minus_lead=axes["DELAY"]-axes[lead],
                delay_divided_by_lead=axes["DELAY"]/axes[lead] if axes[lead] else None)


def detail(row, keys):
    lo = row["start_index"]
    group = keys[lo:lo+row["size"]]
    ts = [r[0] for r in group]
    intervals = [(b-a)*1000 for a,b in zip(ts,ts[1:])]
    disjoint = [(dt, b[1]-a[1]) for a,b,dt in zip(group,group[1:],intervals) if not (a[2] & b[2])]
    rapid = [dt for dt,_ in disjoint if dt <= 80+1e-6]
    common = Counter(round(dt,3) for dt in intervals).most_common(6)
    return dict(**row, start_s=ts[0], end_s=ts[-1], start_beat=group[0][1], end_beat=group[-1][1],
                chord_rows=sum(r[2].bit_count() > 1 for r in group),
                off_sixteenth_grid_rows=sum(abs(4*r[1]-round(4*r[1]))>1e-6 for r in group),
                gap_ms_min_median_max=[min(intervals),statistics.median(intervals),max(intervals)],
                common_gap_ms_counts=common, disjoint_transitions=len(disjoint),
                disjoint_at_most_50ms=sum(dt<=50+1e-6 for dt in rapid),
                disjoint_at_most_80ms=len(rapid),
                adjacent_gap_ratio_at_least_two=sum(max(a,b)>=2*min(a,b)-1e-6 for a,b in zip(intervals,intervals[1:])))


def summarize(lines):
    keys, windows, skipped = [], {}, Counter()
    full = None
    for line in lines:
        kind, *v = line.split()
        if kind == "key":
            t, beat, mask = v
            keys.append((float(t),float(beat),int(mask)))
        elif kind == "skip":
            skipped[int(v[1])] += 1
        elif kind in ("part","full"):
            start, size, effort = int(v[0]), int(v[1]), float(v[2])
            scores = dict(zip(AXES, map(float,v[3:]), strict=True))
            if kind == "full":
                full = dict(key_rows=size, **delta(scores))
            else:
                section = keys[start:start+size]
                rate = sum(r[2].bit_count() for r in section[1:]) / (section[-1][0]-section[0][0])
                windows.setdefault(size,{})[start] = dict(start_index=start,size=size,keys_per_s=rate,
                                                           effort=effort,**delta(scores))
        else:
            raise ValueError(kind)
    assert full and full["key_rows"] == len(keys)
    summaries = {}
    for size in sorted(set(windows) | set(skipped)):
        by = windows.get(size,{})
        grid = [r for i,r in by.items() if i % (size//8)==0 or i==len(keys)-size]
        def rank(key):
            return sorted(grid,key=lambda r: (-key(r),r["start_index"]))
        leaders = Counter(r["lead"] for r in grid)
        leading = [r for r in grid if r["delay_minus_lead"]==0]
        spans = []
        for r in leading:
            lo = r["start_index"]
            end = lo + size - 1
            if spans and lo <= spans[-1]["last_index"]:
                spans[-1]["last_index"] = end
                spans[-1]["windows"] += 1
            else:
                spans.append(dict(first_index=lo,last_index=end,windows=1))
        for interval in spans:
            interval["start_s"] = keys[interval["first_index"]][0]
            interval["end_s"] = keys[interval["last_index"]][0]
        samples = {}
        for name, field in (("hand_effort","effort"), ("key_rate","keys_per_s"), ("delay_axis","DELAY")):
            if not grid:
                continue
            sorted_rows = rank(lambda r: r["scores"][field] if field=="DELAY" else r[field])
            peak = sorted_rows[0]
            i = peak["start_index"]
            adjacent = {"center":detail(peak,keys)}
            for sign, label in ((-1,"before"),(1,"after")):
                neighbor = by.get(i+sign*size)
                if neighbor is not None:
                    adjacent[label] = detail(neighbor,keys)
            samples[name] = adjacent
        summaries[str(size)] = dict(windows=len(grid), extra_neighbor_only=len(by)-len(grid),
            total_skipped_crossing_hold=skipped[size], delay_leads_including_ties=len(leading),
            delay_lead_overlapping_spans=spans, delay_over_notes=sum(r["delay_minus_notes"]>0 for r in grid),
            delay_over_jack=sum(r["delay_minus_jack"]>0 for r in grid), leader_counts=dict(leaders), peaks=samples)
    return {"whole":full, "windows_by_rows":summaries}


def main(args):
    os.umask(0o077)
    args.out.mkdir(parents=True,exist_ok=True)
    for md in args.md5:
        if len(md)!=32 or set(md)-set("0123456789abcdef"):
            raise ValueError("소문자 MD5 필요")
        bms=args.charts/(md+".bms")
        raw=bms.read_bytes()
        if hashlib.md5(raw).hexdigest()!=md: raise ValueError("입력 MD5 불일치")
        native=subprocess.run([args.exe,bms],stdout=subprocess.PIPE,check=True).stdout
        (args.out/(md+".tsv")).write_bytes(native)
        result=summarize(native.decode().splitlines())
        result.update(md5=md,bms_sha256=hashlib.sha256(raw).hexdigest(),binary_sha256=hashlib.sha256(args.exe.read_bytes()).hexdigest(),
                      trace_sha256=hashlib.sha256(native).hexdigest())
        (args.out/(md+".json")).write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe",type=Path)
    p.add_argument("charts",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("md5",nargs="+")
    main(p.parse_args())
