"""정배·원속 및 일정 배속에서 건반과 스크래치의 가상 입력을 실제 단노트 판정에 제공한다."""
import argparse
from collections import Counter, defaultdict
import csv
from fractions import Fraction
import hashlib
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"paparazzi"))
from audit import chart_rows, BPM


def ms(beat,speed):
    return beat * 60000 / (BPM*speed)


def nearest(time):
    return int(time+Fraction(1,2))


def grouped(rows,speed,method):
    # Equal cost solutions take the longest possible first group: prefix feasibility is hereditary.
    if method=="exact":
        return [(ms(b,speed),m) for b,m in rows]
    if method.startswith("ideal"):
        w=int(method[5:])
        output=[]
        start=0
        while start<len(rows):
            first=ms(rows[start][0],speed)
            end=start+1; mask=rows[start][1]
            while end<len(rows) and not rows[end][1]&mask and ms(rows[end][0],speed)-first<=2*w:
                mask|=rows[end][1]
                end+=1
            output.append(((first+ms(rows[end-1][0],speed))/2,mask))
            start=end
        return output
    # A single press per key per half-beat (or quarter-note beat), whether one or two targets occur.
    width=Fraction(1,2) if method.startswith("eighth") else Fraction(1)
    blocks=defaultdict(int)
    for b,m in rows:
        blocks[b//width]|=m
    offset=Fraction(0) if method.endswith("start") else (width-Fraction(1,4))/2
    return [(ms(k*width+offset,speed),m) for k,m in sorted(blocks.items())]


def replay(exe,heads,total,notes,keys,hp=80):
    lines=[f"2 {heads} {total} {hp} {len(notes)} {len(keys)}"]
    lines.extend(f"{lane} {float(t):.15f} {int(focus)}" for t,lane,focus in notes)
    lines.extend(f"{t} {m}" for t,m in sorted(keys.items()))
    return [line.split() for line in subprocess.check_output([exe],input="\n".join(lines)+"\n",text=True).splitlines()]


def controls(exe):
    def run(notes,strokes,hp=80):
        result=replay(exe,2629,425,[(t,1,True)for t in notes],{t:2 for t in strokes},hp)
        return [int(r[3]) for r in result], [round(float(r[5]),4)for r in result]
    for distance,expected in [(0,5),(18,5),(19,4),(40,4),(41,3),(100,3),(101,2),(200,2)]:
        for direction in (-1,1):
            assert run([1000],[1000+direction*distance])[0]==[expected]
    assert run([1000],[799,1000])[0]==[0,5]    # empty POOR leaves the note in place
    assert run([1000],[])[0]==[1]
    # A late BAD consumes its note, then recursively judges the next note with the same press.
    assert run([1000,1150],[1150])[0]==[2,5]
    assert run([1000,1150],[900])[0]==[3,1]
    assert run([1000],[],31.99)[1]==[25.99]
    assert run([1000],[],32.)[1]==[22.]
    assert run([1000],[],2.)[1]==[0.]


def scenario(exe,rows,lo,hi,speed,method,amplitude,phase,context):
    notes=[]; keys=defaultdict(int)
    section=[]; target_count=0
    def press(when,mask):
        t=nearest(when)
        if keys[t]&mask:raise ValueError("겹치는 물리 입력")
        keys[t]|=mask
    for b,raw in rows:
        focus=4*lo<=b<4*hi
        if not focus and not (context and 4*(lo-1)<=b<4*(hi+1)):
            continue
        time=ms(b,speed)
        # Physical 1P loop: scratch lane 0, keys 1..7.
        for k in range(8):
            if raw&(1<<k):notes.append((time,(k+1)%8,focus));target_count+=focus
        if not focus:
            press(time,((raw&127)<<1)|(raw>>7));continue
        if raw&128:press(time,1)
        if raw&127:section.append((b,raw&127))
    plan=grouped(section,speed,method)
    finger_presses=defaultdict(list)
    for i,(t,mask) in enumerate(plan):
        act=t+amplitude*phase*(1 if i%2==0 else -1)
        press(act,mask<<1)
        for k in range(7):
            if mask&(1<<k):finger_presses[k].append(nearest(act))
    logs=replay(exe,2629,425,notes,keys)
    focused=[r for r in logs if r[4]=="1"]
    grades=Counter(int(r[3]) for r in focused)
    hp=[80.]+[float(r[5])for r in focused]
    if sum(grades[i] for i in (1,2,3,4,5))!=target_count and hp[-1]>=2.:
        raise ValueError("구간 일부 미판정")
    return dict(key_chords=len(plan),max_keys_at_chord=max(m.bit_count() for _,m in plan),
                minimum_same_key_press_ms=min(b-a for times in finger_presses.values() for a,b in zip(sorted(times),sorted(times)[1:])),
                target_heads=target_count,pg=grades[5],great=grades[4],good=grades[3],
                bad=grades[2],miss_poor=grades[1],empty_poor=grades[0],unjudged=target_count-sum(grades[i] for i in range(1,6)),
                min_hp=round(min(hp),4),post_hp=round(hp[-1],4),
                bar_end_hp=round(next((float(r[5]) for r in reversed(focused) if int(r[0])<ms(4*hi,speed)),80.),4),
                failed=hp[-1]<2.,neighbor_offgrade=sum(r[4]=="0" and int(r[3])!=5 for r in logs))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("chart","clock","engine","output"):ap.add_argument(k,type=Path)
    args=ap.parse_args()
    rows,_=chart_rows(args.chart,args.clock)
    assert len([m for b,m in rows for i in range(8) if m&(1<<i)])==2629
    assert b"#TOTAL 425" in args.chart.read_bytes().splitlines()
    controls(args.engine)
    data=[]
    for title,(lo,hi) in (("A",(10,14)),("B",(32,36))):
        for rate in (Fraction(1),Fraction(13,10),Fraction(3,2)):
            for method in ("exact","ideal18","ideal40","ideal100","eighth_start","eighth_shift","quarter_shift"):
                for amp,phase in ([(0,1)] if method=="exact" else [(0,1),(12,1),(12,-1),(24,1),(24,-1)]):
                    cfg=(args.engine,rows,lo,hi,rate,method,amp,phase)
                    r=scenario(*cfg,True)
                    isolated=scenario(*cfg,False)
                    diff=any(r[k]!=isolated[k] for k in r if k!="neighbor_offgrade")
                    data.append(dict(section=title,rate=float(rate),schedule=method,jitter_ms=amp,
                                     first_sign=phase,**r,diff_from_isolated=diff))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open("w") as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]),delimiter="\t",lineterminator="\n")
        writer.writeheader();writer.writerows(data)
    print(len(data),"가상 조건, 인접 마디 판정 차이",sum(x["diff_from_isolated"]for x in data),
          "경계 밖 PG 미만",sum(x["neighbor_offgrade"]for x in data),hashlib.sha256(args.output.read_bytes()).hexdigest())


if __name__=="__main__":main()
