"""전곡 문맥에서 구한 손별 작업량을 section_speed.py와 같은 시간창에서 대조한다.

python -S section_speed_work.py WORK_PROBE MD5.bms section_speed_private.json > private_work.json
"""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import accumulate
import hashlib
import json
from pathlib import Path
from subprocess import check_output

from timing_audit import raw_timing


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("probe", type=Path)
    p.add_argument("bms", type=Path)
    p.add_argument("section_summary", type=Path)
    args=p.parse_args()
    data=args.bms.read_bytes()
    summary=json.loads(args.section_summary.read_text())
    if hashlib.sha256(data).hexdigest()!=summary["source_sha256"]:
        raise ValueError("원본 검산 입력 변경")
    _,_,bars,_,_=raw_timing(data)
    begin,end=summary["seconds_half_open"]
    span=end-begin
    rate,=set(summary["rank"])-{"1.0"}
    raw=check_output([args.probe,args.bms,rate],text=True)
    groups=defaultdict(list)
    for line in raw.splitlines():
        order,device,rate,t,left,right,heads=line.split("\t")
        groups[order,device,float(rate)].append((float(t),float(left),float(right),int(heads)))
    out={}
    eps=1e-8
    for (order,device,rate),rows in groups.items():
        times=[r[0] for r in rows]
        key_times=[r[0] for r in rows if r[3]&127]
        totals=[list(accumulate((r[side+1] for r in rows),initial=0.)) for side in range(2)]

        def burden(t):
            lo=bisect_left(times,t-eps)
            hi=bisect_left(times,t+span-eps)
            return [(cs[hi]-cs[lo])*rate/span for cs in totals]

        windows=[]
        for start in key_times:
            if start+span>key_times[-1]+eps:break
            # S 구절 비교와 동일하게 키 타격행이 적어도 두 개인 창을 쓴다.
            lo=bisect_left(key_times,start-eps)
            hi=bisect_left(key_times,start+span-eps)
            if hi-lo>=2:
                windows.append((start,burden(start)))
        if len(windows)!=summary["rank"][str(rate)]["jack"]["windows"]:
            raise ValueError("JACK 검산과 다른 창 집합")
        target=burden(begin)
        best=max(max(v) for _,v in windows)
        outside=[(t,v) for t,v in windows if t+span<=begin+eps or t>=end-eps]
        t,v=max(outside,key=lambda pair:max(pair[1]))
        out[f"{order}/{device}/{rate}"]={
            "left_right_work_per_s":target, "all_window_count":len(windows),
            "higher":sum(max(w)>max(target)+eps for _,w in windows),
            "equal":sum(abs(max(w)-max(target))<=eps for _,w in windows),
            "global_max":best,"outside_best_start_s":t,
            "outside_best_starts_in_measure":bisect_right(bars,t+eps)-1,
            "outside_best_left_right_per_s":v}
    print(json.dumps({"source_sha256":summary["source_sha256"],
                      "probe_sha256":hashlib.sha256(args.probe.read_bytes()).hexdigest(),
                      "measurement":"endurance_study::impulses, full-chart history, max of per-hand sum / playback window seconds",
                      "rates":out},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
