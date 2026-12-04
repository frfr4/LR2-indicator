"""사람이 마디 끝을 직접 지정한 재타와 다음 마디 첫 타의 경계를 실제 S 시간으로 비교한다."""
import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import json
import os
from pathlib import Path
import re
import subprocess
from scan import chart_path, digest, groups

# 동결한 위키 재타 문장. 연결 식은 저자가 실제 지정한 번호만 회수한다.
REFERENCE = re.compile(r'(\d+)・(\d+)小節の最後[^。]*この縦連')

def decode(path, exe):
    data=path.read_bytes()
    if re.search(rb'^\s*#(?:IF|RANDOM|SETRANDOM)\s',data,re.I|re.M):
        raise ValueError("조건부 마디 길이는 본 감사의 지원 범위 밖")
    lengths={}
    all_bars=[]
    for raw in data.splitlines():
        m=re.match(rb'^\s*#([0-9]{3})([0-9a-zA-Z]{2}):\s*(.*)',raw)
        if m:
            bar=int(m[1])
            all_bars.append(bar)
            if m[2]==b'02':lengths[bar]=4*float(m[3].strip())
    beats=[0.]
    for b in range(max(all_bars)+1):
        beats.append(beats[-1]+lengths.get(b,4.))
    notes, bpms, stops = [], [], []
    for line in subprocess.check_output([exe,path],text=True).splitlines():
        k,*vals=line.split()
        v=list(map(float,vals))
        if k=="N":notes.append(v)
        elif k=="B":bpms.append(v)
        elif k=="P":stops.append(v)
        else:raise ValueError("잘못된 시계 자료")
    def seconds(beat):
        t=0.
        for i,(at,bpm) in enumerate(bpms):
            if at>=beat:
                break
            end=min(beat,bpms[i+1][0]) if i+1<len(bpms) else beat
            t+=(end-at)*60/bpm
        for at,dt in stops:
            if t>at+1e-6:t+=dt
        return t
    worst=max(abs(seconds(b)-t) for b,t,e,l in notes)
    if worst>2e-6:raise ValueError("원본 발음 행과 마디 시계 불일치")
    key_rows=defaultdict(set)
    time={}
    for b,t,e,l in notes:
        if l<8:
            key_rows[b].add(int(l))
            time[b]=t
    note_beats=sorted(key_rows)
    return dict(beats=beats,notes=notes,keys=key_rows,times=time,order=note_beats,seconds=seconds,
                profile=dict(max_note_clock_error_s=worst,nonstandard_bar_lengths=len(lengths),
                             bpm_changes=len(bpms)-1,stops=len(stops),judged_heads=len(notes)))

def inspect(d,i):
    start,end=d['beats'][i:i+2]
    order=d['order']
    ix=bisect_left(order,end)
    ix_start=bisect_left(order,start)
    here=order[ix_start:ix]
    following=ix<len(order) and abs(order[ix]-end)<1.e-8
    shared=sorted(d['keys'][here[-1]]&d['keys'][order[ix]]) if following and here else []
    direct=[]
    for key in shared:
        left,right=ix-1,ix
        while left>0 and key in d['keys'][order[left-1]]:
            left-=1
        while right+1<len(order) and key in d['keys'][order[right+1]]:
            right+=1
        direct.append(dict(key=key,adjacent_heads=right-left+1,first_s=d['times'][order[ix-1]],
                           second_s=d['times'][order[ix]],interval_ms=1000*(d['times'][order[ix]]-d['times'][order[ix-1]])))
    inside=[b for b in here if b>=end-1]
    internal_direct=[sorted(d['keys'][a]&d['keys'][b]) for a,b in zip(inside,inside[1:])]
    return dict(source_bar=i,length_beats=end-start,duration_s=d['seconds'](end)-d['seconds'](start),
                key_heads=sum(len(d['keys'][b]) for b in here),within_last_beat_direct_pairs=sum(bool(s) for s in internal_direct),
                following_downbeat_has_key=following,boundary_keys=shared,boundary_direct=direct)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path);ap.add_argument("clock",type=Path)
    args=ap.parse_args()
    os.umask(0o077)
    p=args.private.resolve()
    out=p/"jackroles-sections-20261204"
    ids=groups(p/"radarlearn-20261204/data")["train"]
    passages=[]
    for rec in json.loads((out/"wiki-candidates.json").read_text()):
        m=REFERENCE.search(rec["text"])
        if not m:continue
        md=rec["md5"]
        if md not in ids:raise ValueError("훈련 원곡 누수")
        bars=list(map(int,m.groups()))
        d=decode(chart_path(p,md),args.clock.resolve())
        rows=[inspect(d,i) for i in range(len(d["beats"])-1)]
        exclude={i+j for i in bars for j in (-1,0)}
        for convention,targets in (("number_is_bms_measure",bars),("first_bar_is_one",[n-1 for n in bars])):
            for i in targets:
                r=rows[i]
                choices=[q for q in rows if q['key_heads'] and q['source_bar'] not in exclude and
                         all(abs(q['source_bar']-k)>1 for k in exclude)]
                control=min(choices,key=lambda q:(abs(round(1e6*(q['duration_s']-r['duration_s']))),
                                                abs(q['key_heads']-r['key_heads']),abs(q['source_bar']-i),q['source_bar']))
                passages.append(dict(page=rec['page'],md5=md,chart_sha256=digest(chart_path(p,md).read_bytes()),
                            convention=convention,physical=r,comparison=control,clock=d['profile'],
                            nonempty_chart_bars=sum(bool(q['key_heads']) for q in rows),
                            chart_bars_with_boundary_rehit=sum(bool(q['boundary_keys']) for q in rows)))
    if not passages:raise ValueError("고정 원문에서 지정 마디 발견 실패")
    (out/'matched.json').write_text(json.dumps(passages,indent=2)+'\n')
    for r in passages:
        print(r['convention'],r['physical'],r['comparison'],r['clock'])
if __name__=="__main__":
    main()
