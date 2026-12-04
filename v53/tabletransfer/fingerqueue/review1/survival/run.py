"""원본 네이티브 타건을 재측정하고, 정답이나 개인 기록 없이 구간·게이지를 대조한다."""
import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
QUEUE = HERE.parents[1]
sys.path.insert(0, str(QUEUE.parent / "blind30"))
from timing_audit import raw_timing

KEYS = "first last heads key_heads key_rows total gain poor hard_budget peak4 peak8 peak16".split()
PHASES = [("early", 0, 1/3), ("middle", 1/3, 2/3),
          ("middle_late", 2/3, 5/6), ("ending", 5/6, 1)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def describe(summary):
    d = dict(zip(KEYS, map(float,summary), strict=True))
    d["duration"] = d["last"]-d["first"]
    d["key_heads_s"] = d["key_heads"]/d["duration"]
    d["key_rows_s"] = d["key_rows"]/d["duration"]
    return d


def judgments(count, start, gain, scenario):
    # Scene04_Play::ApplyJudge. 일반 단곡 EASY, 빈 POOR/지뢰 없음.
    hp = start
    for i in range(count):
        change = gain
        if scenario == "all_good" or (scenario == "good_each_10th" and (i+1)%10 == 0):
            change = gain/2
        elif scenario == "bad_last" and i == count-1:
            change = -3.2
        elif scenario == "poor_last" and i == count-1:
            change = -4.800000000000001
        hp = min(100., max(2., hp+change))
    return hp


def suffix_limits(when, weight, bars, gain):
    result = {}
    for start in (2,18,20,22):
        scenarios = ("great","all_good","good_each_10th","bad_last","poor_last") if start==20 else ("great",)
        for scenario in scenarios:
            lo, hi = 0, int(weight.sum())
            assert judgments(hi,start,gain,scenario) >= 80
            while lo < hi:
                mid = (lo+hi)//2
                if judgments(mid,start,gain,scenario)>=80:
                    hi=mid
                else:
                    lo=mid+1
            assert judgments(lo-1,start,gain,scenario)<80<=judgments(lo,start,gain,scenario)
            counts=weight[::-1].cumsum()[::-1]
            i=int(np.flatnonzero(counts>=lo)[-1])
            result[f"{start}_{scenario}"]=dict(required_heads=lo,first_remaining_s=when[i],
                bms_bar=int(np.searchsorted(bars,when[i]+1e-8,side="right")-1),
                available_from_row=int(counts[i]),available_after_row=int(counts[i]-weight[i]),
                final_from_row=judgments(int(counts[i]),start,gain,scenario))
    return result


def phase_windows(when, bars, weight, cost, gains):
    # 1e-8은 유리수 마디시계와 native 초 표기 경계의 부동소수점 오차만 보정한다.
    first,last=when[0],when[-1]
    windows=[]
    for bar in range(len(bars)-4):
        t0,t1=bars[bar],bars[bar+4]
        i,j=np.searchsorted(when,[t0-1e-8,t1-1e-8])
        if i==j:
            continue
        n=int(weight[i:j].sum())
        scores=(cost[i:j].sum(axis=0)/n)**.25
        windows.append(dict(bar=bar,t0=t0,t1=t1,heads=n,heads_after=int(weight[j:].sum()),
            effort=float(np.median(scores)),kb=list(scores[:6]),pad=list(scores[6:])))
    phases={}
    for name,left,right in PHASES:
        t0,t1=first+(last-first)*left,first+(last-first)*right
        group=[x for x in windows if x["t0"]>=t0-1e-8 and x["t1"]<=t1+1e-8]
        best=max(group,key=lambda x:x["effort"]).copy()
        best["eligible_windows"]=len(group)
        best["raw_recovery"]=best["heads_after"]*gains
        phases[name]=best
    return phases


def burst(when, key, n):
    k=np.flatnonzero(key)
    speed=(n-1)/(when[k[n-1:]]-when[k[:1-n]])
    # 규칙적인 BMS의 동일 속도에서 부동소수점 잡음으로 뒷구절이 선발되지 않도록 첫 동률을 택한다.
    top=np.flatnonzero(np.isclose(speed,speed.max(),rtol=1e-9,atol=1e-8))
    i=int(top[0])
    idx=k[i:i+n]
    keys=key[idx]
    lane_dt=[]
    for lane in range(7):
        hits=when[idx[(keys&(1<<lane))!=0]]
        lane_dt.extend(np.diff(hits))
    return dict(t0=when[idx[0]],t1=when[idx[-1]],rows_per_s=speed[i],
        tied_starts=len(top),heads=sum(int(v).bit_count() for v in keys),
        max_width=max(int(v).bit_count() for v in keys),lanes=int(np.bitwise_or.reduce(keys)).bit_count(),
        min_same_lane_ms=1000*min(lane_dt) if lane_dt else None)


def chart_detail(exe, path, private, summary):
    raw=subprocess.check_output([exe,"--rows"],input=(str(path)+"\n").encode())
    (private/(path.stem+".tsv")).write_bytes(raw)
    head, *lines=raw.decode().splitlines()
    if describe(head.split("\t")[1:])!=summary:
        raise ValueError("전수 요약과 정밀 판독이 다릅니다")
    a=np.array([line.split("\t")[1:] for line in lines],dtype=float)
    when,key,wheel=a[:,0],a[:,1].astype(int),a[:,2].astype(int)
    weight=np.array([v.bit_count() for v in key])+wheel
    assert int(weight.sum())==summary["heads"]
    data=path.read_bytes()
    if re.search(rb"(?im)^#\d{3}[DE][1-9]:.*[1-9A-Z]",data):
        raise ValueError("지뢰 채널이 있어 EASY 가정과 다릅니다")
    tempos,stops,bars,_,_=raw_timing(data)
    if len(tempos)!=1 or stops:
        raise ValueError("이 두 원본의 단일 BPM이 바뀌었습니다")
    # 실제 게임은 두 정수를 먼저 float로 나눈 뒤 double 상수 1.2를 곱한다.
    gain=float(np.float32(summary["total"])/np.float32(summary["heads"]))*1.2
    limits=suffix_limits(when,weight,bars,gain)
    middle=phase_windows(when,bars,weight,a[:,3:],gain)
    br={w:burst(when,key,w) for w in (4,8,16)}
    for row in br.values():
        row["bms_bar"]=int(np.searchsorted(bars,row["t0"]+1e-8,side="right")-1)
    close_bar=limits["20_great"]["bms_bar"]
    onsets=when[key!=0]
    eight_rate=7/(onsets[7:]-onsets[:-7])
    rate_counts={str(threshold):int((eight_rate>=threshold-1e-8).sum())
                 for threshold in (15,20,25,30)}
    recovery=[]
    for m in range(close_bar-4,close_bar+5):
        n=int(weight[when>=bars[m]-1e-8].sum())
        j=(when>=bars[m]-1e-8)&(when<bars[m+1]-1e-8)
        num=int(weight[j].sum())
        after=n-num
        recovery.append(dict(bar=m,time=bars[m],heads_in_bar=num,
            last_head_s=float(when[j][-1]) if j.any() else None,
            minimum_start_at_boundary=max(2.,80.-n*gain),
            minimum_start_after_bar=max(2.,80.-after*gain),heads_after_boundary=n,
            **{z:judgments(n,20,gain,z) for z in ("great","good_each_10th","bad_last","poor_last")}))
    return dict(**summary,source_sha256=sha(path),game_easy_gain=gain,tempo=tempos[0][1],
        scratch=int(wheel.sum()),bursts=br,phases=middle,limits=limits,near_cutoff=recovery,
        eight_row_windows=len(eight_rate),eight_row_thresholds=rate_counts)


def run(root, source, public):
    out=root/"fingerqueue-20261204/review1/survival"
    out.mkdir(parents=True,exist_ok=True)
    exe=out/"measure"
    subprocess.run(["c++","-std=c++17","-O2","-I"+str(source/"LR2/chart_radar"),
                    "-I"+str(source/"dep/sqlite"),str(HERE/"measure.cpp"),"-l:libsqlite3.so.0","-o",exe],check=True)
    keys=re.findall(r"md5=([a-f0-9]{32})",(QUEUE/"게이지비교.md").read_text())
    assert len(keys)==6
    lookup={r["md5"]:r["family"] for r in csv.DictReader((root/"tabletransfer/splits.tsv").open(),delimiter="\t")}
    block={lookup[k] for k in keys}
    with np.load(root/"tabletransfer/nested-s/final.npz") as d:
        assert d["train"].all() and len(d["md5"])==1568 and all(lookup[k]==f for k,f in zip(d["md5"],d["family"]))
        train=sorted(str(k) for k in d["md5"] if lookup[k] not in block)
    def resolve(k):
        for sub in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external"):
            p=root/sub/(k+".bms")
            if p.is_file():
                if hashlib.md5(p.read_bytes()).hexdigest()!=k:
                    raise ValueError("원본 MD5 불일치")
                return p
        raise FileNotFoundError(k)
    paths={k:resolve(k) for k in [*train,*keys[-2:]]}
    catalog=subprocess.check_output([exe],input="".join(str(p)+"\n" for p in paths.values()).encode())
    (out/"catalog.tsv").write_bytes(catalog)
    rows={}
    for line in catalog.decode().splitlines():
        k,*values=line.split("\t")
        rows[k]=describe(values)
    assert list(rows)==list(paths)
    b=rows[keys[-1]]
    def distance(k):
        return sum(abs(math.log(rows[k][c]/b[c])) for c in ("key_heads_s","duration"))
    selected=[]
    used=set()
    for k in sorted(train,key=lambda k:(distance(k),k)):
        if lookup[k] not in used:
            selected.append(k)
            used.add(lookup[k])
        if len(selected)==20:
            break
    slow=min(selected,key=lambda k:(rows[k]["peak8"],k))
    fast=min(selected,key=lambda k:(-rows[k]["peak8"],k))
    assert slow!=fast and lookup[slow]!=lookup[fast]
    neighbors={"slow":{**rows[slow],"md5":slow},"fast":{**rows[fast],"md5":fast},
        "count":len(used),"peak8_median":float(np.median([rows[k]["peak8"] for k in selected])),
        "max_distance":max(map(distance,selected)),
        "at_least_B_peak8":sum(rows[k]["peak8"]>=b["peak8"]-1e-8 for k in selected)}
    data={"development_charts":len(train),"development_families":len({lookup[k] for k in train}),
        "excluded_review_families":len(block),"matched_neighbors":neighbors,
        "pair":{tag:chart_detail(exe,paths[k],out,rows[k]) for tag,k in zip("AB",keys[-2:])}}
    def encode(v):
        if isinstance(v,np.integer):return int(v)
        raise TypeError(type(v))
    payload=json.dumps(data,indent=2,ensure_ascii=False,default=encode,allow_nan=False)+"\n"
    (out/"result.json").write_text(payload)
    if public: public.write_text(payload)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("private",type=Path)
    args.add_argument("source",type=Path)
    args.add_argument("--public",type=Path)
    opt=args.parse_args()
    run(opt.private.resolve(),opt.source.resolve(),opt.public)
