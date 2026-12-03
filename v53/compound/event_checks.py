"""Event-level controls, exhaustive small-sequence oracle, and timing dilation on preserved real BMS."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
import subprocess
import tempfile
from pathlib import Path

from audit import HERE, write
from controls import bms, controls
from event_timing import MOVEMENTS, compound_bouts, frontier, groups_at_rate, movement, onset_load, rates, read_charts


def exhaustive():
    checked = 0
    for n in range(1, 7):
        for levels in itertools.product((0,1,3,7),repeat=n):
            t=[0]
            for j in range(n):
                t.append(t[-1]+(j%3+1)*1000)
            curve=frontier(t,levels)
            for floor in (.5,1.,2.,3.,5.,7.,8.):
                brute=max((t[b+1]-t[a] for a in range(n) for b in range(a,n) if min(levels[a:b+1])>=floor),default=0)
                found=max((end-start for rate,start,end,_ in curve if rate>=floor),default=0)
                assert brute==found and brute==max((b-a for a,b in groups_at_rate(t,levels,floor)),default=0)
                checked+=1
    return checked


def fixtures():
    def chain(first, gap, n):
        return [(first+i*gap,1) for i in range(n)]
    base = chain(1200,6,2750)
    return {
        "75ms":bms(chain(1200,3,4)),
        "7.35s":bms(chain(1200,6,148)),
        "137.45s":bms(base),
        "slow_200ms_between_strikes":bms(chain(1200,24,41)),
        "two_separate_bursts":bms(chain(1200,3,4)+chain(3500,3,4)),
        "one_simultaneous_input":bms([(1200,7)]),
        "short_burst_inside_long_jack":bms(base+[(1200+120*60+3+i*6,1) for i in range(3)]),
        "overlapping":controls()["phases_together"],
        "separate":controls()["phases_apart"],
    }


def synthetic(exe,dest):
    rows=[]
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);names={}
        for name,content in fixtures().items():
            key=hashlib.md5(content).hexdigest()
            names[key]=name
            (root/(key+".bms")).write_bytes(content)
        out=root/"events.tsv"
        with out.open("w") as stream:
            subprocess.run([str(exe.resolve()),*sorted(root.glob("*.bms"))],stdout=stream,check=True)
        for key,events in read_charts(out):
            name=names[key]
            t,work=movement(events,"same_key")
            speed=rates(t,work)
            curve=frontier(t,speed)
            max_rate=max(speed,default=0)
            rate = {"75ms":40.,"two_separate_bursts":40.,"slow_200ms_between_strikes":5.,
                    "short_burst_inside_long_jack":40.}.get(name,20.)
            intervals=groups_at_rate(t,speed,rate)
            spans=[(b-a)/1e6 for a,b in intervals]
            expected={
                "75ms":[.075],"7.35s":[7.35],"137.45s":[137.45],"two_separate_bursts":[.075,.075],
                "slow_200ms_between_strikes":[8.],"one_simultaneous_input":[],
                "short_burst_inside_long_jack":[.15],
            }
            if name in expected:
                assert spans==expected[name],(name,spans)
            if name=="short_burst_inside_long_jack":
                assert groups_at_rate(t,speed,20.)==[(0,137450000)],curve
            if name == "one_simultaneous_input":
                assert onset_load(events)["max_simultaneous_keys"] == 3
                assert onset_load(events)["rows_by_key_count"][3] == 1
            compound=compound_bouts(events,{"moving_grip":8.,"uneven_new_key":1.})
            if name in ("overlapping","separate"):
                assert compound["relationship"]==("overlap" if name=="overlapping" else "separate"),compound
            rows.append([name,key,max_rate,rate,len(spans),max(spans,default=0.),len(curve),compound["relationship"]])
    write(dest/"event-controls.tsv",["case","md5","fastest_same_key_rate","comparison_rate","bouts",
          "longest_at_rate_s","frontier_points","grip_timing_relation"],sorted(rows))


def reviewed_example(dest):
    # Picked to inspect a discrepancy. This is a regression case, not a tuning label.
    md = "afc2ca303065298c51f43f249e26ebff"
    with gzip.open(dest / "charts.tsv.gz", "rt") as f:
        row = next(r for r in csv.DictReader(f, delimiter="\t") if r["md5"] == md)
    events = next(events for key, events in read_charts(dest / "key-events.tsv.gz") if key == md)
    times, work = movement(events, "lane_1")
    intervals = groups_at_rate(times, rates(times, work), 5)
    start, end = max(intervals, key=lambda span: span[1] - span[0])
    count = times.index(end) - times.index(start) + 1
    assert (start, end, count) == (24527687, 36742671, 64)
    return {"md5": md, "title": row["title"], "observed_players": int(row["players"]),
            "official_hard": float(row["official_hard"]), "community_mentions": row["community_mentions"],
            "v53C_strong_axes": row["strong_axes"], "movement": "lane_1", "comparison_rate": 5,
            "start_us": start, "end_us": end, "duration_us": end - start, "onsets": count}


def real_checks(extracted,dest):
    # The new native extractor must reproduce every archived column on the same BMS files.
    with gzip.open(dest/"events.tsv.gz","rt") as old, extracted.open() as new:
        a,b=csv.reader(old,delimiter="\t"),csv.reader(new,delimiter="\t")
        for x,y in itertools.zip_longest(a,b):
            assert x==y[:-1],"legacy extraction changed"
    checked = 0
    chart_ids, lower, upper = set(), set(), set()
    for md,events in read_charts(dest/"key-events.tsv.gz"):
        transformed=[(t*3+123457,m,s) for t,m,s in events]
        for name in MOVEMENTS:
            t,work=movement(events,name)
            t3,w3=movement(transformed,name)
            assert work==w3
            a=frontier(t,rates(t,work));b=frontier(t3,rates(t3,w3))
            assert len(a)==len(b)
            for (r,s,e,n),(r3,s3,e3,n3) in zip(a,b):
                assert (s3,e3,n3)==(3*s+123457,3*e+123457,n) and math.isclose(r,3*r3,rel_tol=1.e-12)
                if e-s < 500000:lower.add(md)
                if e-s > 90000000:upper.add(md)
            checked+=1
        chart_ids.add(md)
    return {"real_charts":len(chart_ids),"chart_movement_checks":checked,
            "charts_with_frontier_under_half_second":len(lower),"charts_with_frontier_over_90s":len(upper)}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=Path)
    p.add_argument("extracted",type=Path)
    p.add_argument("dest",type=Path,nargs="?",default=HERE/"results")
    args=p.parse_args()
    synthetic(args.exe,args.dest)
    result=real_checks(args.extracted,args.dest)
    result["reviewed_example"] = reviewed_example(args.dest)
    result["oracle_checks"]=exhaustive()
    result["native_synthetic_charts"]=len(fixtures())
    (args.dest/"event-checks.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
