"""SP7 고정 그립 구절의 원속/순수 배속 S JACK·CHORD와 7키 중복 최소 대조.

python -S section_speed.py PROBE MD5.bms FIRST_MEASURE LAST_MEASURE RATE > PRIVATE.json
마디 번호는 BMS 원본 기준(0부터)이며 끝 마디를 포함한다. 결과는 비공개로 저장한다.
"""
import argparse
import hashlib
import json
import subprocess
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path

from timing_audit import raw_timing


def minimal_grip(masks):
    """첫·끝 그립을 고정하고 회전 배치 중 연속 중첩 수, 연속 3타 수를 차례로 최소화."""
    original = masks[0]
    if len(set(masks)) != 1 or len(masks)<2:
        raise ValueError("고정 그립 두 행 이상 필요")
    rots = [((original<<i)|(original>>(7-i)))&127 for i in range(7)]
    states = {(0,0):(0,0,0,(original,))}
    for i in range(1,len(masks)):
        after = {}
        for (old, prev_overlap), (common, triple, turn, path) in states.items():
            for pos in ([0] if i==len(masks)-1 else range(7)):
                shared = rots[old] & rots[pos]
                cost = (common+shared.bit_count(), triple+(shared&prev_overlap).bit_count(),
                        turn+((pos-old)%7!=1), path+(rots[pos],))
                key = (pos,shared)
                if key not in after or cost < after[key]:
                    after[key]=cost
        states=after
    return min(states.values())[-1]


def physical(rows):
    masks = [mask for _,mask in rows]
    lane_time = [[] for _ in range(7)]
    for time,mask in rows:
        for k in range(7):
            if mask & (1<<k):
                lane_time[k].append(time)
    gaps = [b-a for times in lane_time for a,b in zip(times,times[1:])]
    return {"rows":len(masks), "key_heads":sum(m.bit_count() for m in masks),
            "first_head_s":rows[0][0], "last_head_s":rows[-1][0],
            "grips":dict(Counter(masks)), "lane_heads":[len(ts) for ts in lane_time],
            "adjacent_key_repeats":sum((a&b).bit_count() for a,b in zip(masks,masks[1:])),
            "within_lane_interval_s_counts":dict(Counter(round(gap,9) for gap in gaps))}


def main():
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument("probe",type=Path)
    arg.add_argument("bms",type=Path)
    arg.add_argument("first",type=int)
    arg.add_argument("last",type=int)
    arg.add_argument("rate",type=float)
    args=arg.parse_args()
    if args.first<0 or args.last<args.first or args.rate<=1:
        arg.error("유효한 마디 범위 및 가속 배율 필요")
    data=args.bms.read_bytes()
    if hashlib.md5(data).hexdigest()!=args.bms.stem:
        raise ValueError("원본 MD5 불일치")
    tempo,_,bars,_,_=raw_timing(data)
    begin,end=bars[args.first],bars[args.last+1]
    span=end-begin
    proc=subprocess.Popen([args.probe,args.bms],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    heads=[]
    holds=[]
    for line in proc.stdout:
        tag,*parts=line.rstrip().split("\t")
        if tag=="BASE":
            base_jack, base_chord, total=map(float,parts)
        elif tag=="EDGE":
            t,mask,held=parts
            heads.append((float(t),int(mask)))
            holds.append(int(held))
        elif tag=="READY":
            break
    else:
        raise RuntimeError(f"C++ 원본 검산 실패 {proc.wait()}")
    key_rows=[(t,m&127) for t,m in heads if m&127]
    keys_times=[t for t,_ in key_rows]
    n=len(keys_times)
    eps=1e-8
    bound=lambda t: bisect_left(keys_times,t-eps)
    first,last=bound(begin),bound(end)
    selected=key_rows[first:last]
    if any(held&127 for (t,_),held in zip(heads,holds) if begin-eps<=t<end-eps):
        raise ValueError("LN 등장 시 고정 그립 회전은 제약조건을 보존하지 못함")
    control=minimal_grip([m for _,m in selected])
    targets={k:(lo,hi,[]) for k,lo,hi in [
        ("whole",0,n),("focus",first,last),("prefix",0,first),("suffix",last,n),
        ("preceding",bound(begin-span),first),("following",last,bound(end+span))] if hi-lo>=2}
    changes=[(i,m) for i,m in enumerate(control,first) if m!=key_rows[i][1]]
    targets["whole_control"]=(0,n,changes)
    targets["focus_control"]=(first,last,changes)
    # 모든 건반 판정행에서 시작하는 원속 동일 시간폭 창. 배속 간 표본 인덱스를 고정한다.
    for i,t in enumerate(keys_times):
        stop=t+span
        if stop>keys_times[-1]+eps:
            break
        j=bound(stop)
        if j-i>=2:
            targets[f"window_{i}"]=(i,j,[])
    commands=[]
    for name,(lo,hi,updates) in targets.items():
        for rate in (1.,args.rate):
            extra="".join(f" {i} {m}" for i,m in updates)
            commands.append(f"{name} {lo} {hi} {rate}{extra}\n")
    raw,_=proc.communicate("".join(commands))
    if proc.returncode:
        raise RuntimeError(f"C++ 구절 검산 실패 {proc.returncode}")
    scores={}
    for line in raw.splitlines():
        tag,name,rate,jack,chord=line.split("\t")
        assert tag=="SCORE"
        scores.setdefault(name,{})[float(rate)]=[float(jack),float(chord)]
    assert set(scores)==set(targets) and all(set(s)=={1.,args.rate} for s in scores.values())
    assert scores["whole"][1.]==[base_jack,base_chord]
    rank={}
    focus_name=f"window_{first}"
    if first>=n or abs(keys_times[first]-begin)>eps or targets.get(focus_name)!=targets["focus"]:
        raise ValueError("선택 마디 첫 타건 및 동등 길이 창 시작점 불일치")
    windows=[k for k in targets if k.startswith("window_")]
    for rate in (1.,args.rate):
        rank[rate]={}
        for axis,idx in (("jack",0),("chord",1)):
            order=sorted(windows,key=lambda name:-scores[name][rate][idx])
            best=[]
            for name in order:
                i,j,_=targets[name]
                left=keys_times[i]
                if left<end-eps and left+span>begin+eps:continue
                if any(abs(left-rec["start"])<span-eps for rec in best):continue
                bars0=bisect_right(bars,left+eps)-1
                best.append({"start":left,"first_measure":bars0,"window_end_s":left+span,
                             "score":scores[name][rate],"physical":physical(key_rows[i:j])})
                if len(best)==3:break
            value=scores["focus"][rate][idx]
            rank[rate][axis]={"windows":len(order),"higher":sum(scores[k][rate][idx]>value+1e-9 for k in order),
                              "equal":sum(abs(scores[k][rate][idx]-value)<=1e-9 for k in order),
                              "outside_best_nonoverlap":best}
    summary={"md5":args.bms.stem,"source_sha256":hashlib.sha256(data).hexdigest(),
             "probe_sha256":hashlib.sha256(args.probe.read_bytes()).hexdigest(),
             "total":total,"measure_range":[args.first,args.last],"seconds_half_open":[begin,end],
             "tempo_at_begin":next(bpm for t,bpm,_ in reversed(tempo) if t<=begin+eps),
             "within_section_tempo_changes":[(t,bpm) for t,bpm,_ in tempo if begin+eps<t<end-eps],
             "scratch_heads":sum(bool(m&128) for t,m in heads if begin-eps<=t<end-eps),
             "actual":physical(selected),"rotated":physical([(row[0],m) for row,m in zip(selected,control)]),
             "control_masks":list(control),"rank":rank,
             "section_scores":{k:v for k,v in scores.items() if not k.startswith("window_")}}
    print(json.dumps(summary,indent=2,ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
