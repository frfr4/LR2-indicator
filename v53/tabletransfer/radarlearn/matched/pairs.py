"""대상 손동작만 다른 실제 구절을 짝지으며, 라벨·기존 축 점수는 읽지 않는다."""
import argparse
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import statistics
from collect import boundary,digest

@dataclass
class Window:
    md:str; family:str; fold:int; held:int; kind:str; n:int; width:int; start:float; end:float; bpm:float
    beat_a:float; beat_b:float; min_gap:float; max_gap:float; held_mask:int; common:int; rehit:int
    before:int; after:int; scratch_before:int; scratch_after:int; voice:int; heads:int; phase:float
    voice_rows:list; all_rows:list; shape:tuple; widths:tuple

def events(text):
    output=[]
    for e in text:
        t,m=e.split(",");output.append((float(t),int(m)))
    return output

def read(out,allow):
    rows=[]
    with (out/"candidates.tsv").open() as f:
        for line in f:
            x=line.split();md=x[0];meta=allow[md];n=int(x[3]);held=int(x[12])
            voice=events(x[22:22+n]);all_rows=events(x[-1].split(";"))
            shape=tuple(sorted(sum(((m >> k)&1)<<j for j,(_,m) in enumerate(all_rows))
                               | (((held>>k)&1)<<len(all_rows)) for k in range(7)))
            window=Window(md,meta["family"],int(meta["fold"]),int(x[1]),x[2],n,int(x[4]),*map(float,x[5:12]),
                          *map(int,x[12:21]),float(x[21]),voice,all_rows,shape,
                          tuple(m.bit_count() for _,m in all_rows))
            if sum(window.widths)!=window.heads:raise ValueError("전체 타건 수 불일치")
            rows.append(window)
    return rows

def physical(w,mapping):
    masks=[m for _,m in w.voice_rows]
    anchor=w.held_mask or w.common
    # 단순 재타에서 항상 재사용하는 모든 키를 따로 둔다. 이미 지속하는 LN은 누름으로 세지 않는다.
    anchor_digits=sum(mapping[i] for i in range(7) if anchor & (1<<i))
    same=opposite=adj=0
    for a,b in zip(masks,masks[1:]):
        changed=sum(mapping[i] for i in range(7) if b & ~a & (1<<i))
        released=sum(mapping[i] for i in range(7) if a & ~b & (1<<i))
        for side in (0,4):
            new=(changed>>side)&15;old=(released>>side)&15
            if not (new and old):continue
            if anchor_digits & (15<<side):
                same+=1;adj+=bool(new & ((old<<1)|(old>>1)))
            else:opposite+=1
    return dict(same_hand_exchange=same,opposite_hand_exchange=opposite,adjacent_digit_exchange=adj)

def ratio(a,b):
    return max(a,b)/min(a,b)-1.

def compare(a,b):
    if a.family==b.family:return None
    bg=ratio(a.bpm,b.bpm)
    if bg>.06+1e-9 or abs(a.phase-b.phase)>.25+1e-9:return None
    dt=ratio(a.end-a.start,b.end-b.start)
    if dt>.03+1e-9:return None
    pre=abs(a.before-b.before);post=abs(a.after-b.after)
    sc1=abs(a.scratch_before-b.scratch_before);sc2=abs(a.scratch_after-b.scratch_after)
    if max(pre,post)>4 or max(sc1,sc2)>1:return None
    # 전체 건반 행 폭/개수와 총 타건 수를 그룹 키에서 먼저 맞춘다.
    ga=[y[0]-x[0] for x,y in zip(a.all_rows,a.all_rows[1:])]
    gb=[y[0]-x[0] for x,y in zip(b.all_rows,b.all_rows[1:])]
    step=max((ratio(x,y) for x,y in zip(ga,gb,strict=True)),default=0.)
    if step>.05+1e-9:return None
    if b.kind=="fixed":
        side=7 if (a.held_mask or a.common)&7 else 120
        if not any(m&side for _,m in b.voice_rows):return None
        if a.held and not (b.held_mask&side):return None
    cost=step/.05+dt/.03+bg/.06+abs(a.phase-b.phase)/.25+(pre+post)/8+(sc1+sc2)/2
    return cost

def windows_key(w,iso):
    return (w.held,w.n,w.width,w.voice,w.widths,w.shape if iso else None)

def proposals(wins):
    table=defaultdict(list)
    for b in wins:
        if b.kind in ("moving_other","fixed"):
            table[b.kind,windows_key(b,b.kind=="moving_other")].append(b)
    groups=defaultdict(dict)
    for a in wins:
        if a.kind!="moving_same":continue
        for target in ("fixed","moving_other"):
            group=("LN" if a.held else "press")+("_isomorphic" if target=="moving_other" else "_fixed")
            for b in table[target,windows_key(a,target=="moving_other")]:
                cost=compare(a,b)
                if cost is None:continue
                identity=tuple(sorted([a.family,b.family]))
                key=(a.fold!=b.fold,round(cost,8),-a.n,a.md,a.start,b.md,b.start)
                old=groups[group,a.n].get(identity)
                if old is None or key<old[0]:groups[group,a.n][identity]=(key,a,b)
    return {k:deque(sorted(v.values(),key=lambda z:z[0])) for k,v in groups.items()}

def describe(w,maps):
    return dict(chart=w.md,expanded_family=w.family,old_fold=w.fold,kind=w.kind,voice_mask=w.voice,voice_width=w.width,
                voice_heads=w.n*w.width,whole_key_heads=w.heads,voice_rows=w.voice_rows,all_rows=w.all_rows,
                start=w.start,end=w.end,start_beat=w.beat_a,end_beat=w.beat_b,bpm=w.bpm,
                playtime_fraction=w.phase,ln_held_mask=w.held_mask,common_pressed_mask=w.common,
                voice_adjacent_rehits=w.rehit,whole_adjacent_rehits=sum((a[1]&b[1]).bit_count()
                for a,b in zip(w.all_rows,w.all_rows[1:])),key_heads_halfsecond=[w.before,w.after],
                scratch_heads_halfsecond=[w.scratch_before,w.scratch_after],
                geometry={name:physical(w,m) for name,m in maps.items()})

def metrics(values):
    return dict(min=min(values),median=statistics.median(values),max=max(values)) if values else {}

def build(private,out):
    os.umask(0o077)
    data=private/"radarlearn-20261204/data"
    allow,border=boundary(data);src=json.loads((out/"source.json").read_bytes())
    if border!=src["version"]["boundary"] or digest(out/"candidates.tsv")!=src["tsv_sha256"]:raise ValueError("경계/입력 불일치")
    maps={}
    for line in (out/"maps.tsv").read_text().splitlines():
        order,device,*m=line.split();maps[order+"_"+device]=list(map(int,m))
    assert len(maps)==12
    wins=read(out,allow);by=proposals(wins)
    ready=defaultdict(set)
    for (g,n),values in by.items():
        for _,a,b in values:ready[g].add(tuple(sorted((a.family,b.family))))
    # 희귀한 전체 고정 LN 대비를 먼저 주되 네 비교군을 번갈아 선택한다. 한 원곡은 한 쌍에서만 쓴다.
    chosen=[];used=set();cap=96
    while len(chosen)<cap:
        changed=False
        for group in ("LN_fixed","LN_isomorphic","press_isomorphic","press_fixed"):
            for n in (7,5,4):
                q=by.get((group,n))
                while q:
                    key,a,b=q.popleft()
                    if a.family in used or b.family in used:continue
                    used.update((a.family,b.family))
                    chosen.append((group,a,b));changed=True;break
                if len(chosen)==cap:break
            if len(chosen)==cap:break
        if not changed:break
    pairs=[]; summary={}
    for g,a,b in chosen:
        assert a.family!=b.family and a.widths==b.widths and a.heads==b.heads and compare(a,b) is not None
        if g.endswith("isomorphic"):assert a.shape==b.shape
        pair_key="|".join((g,a.md,str(a.start),str(a.end),b.md,str(b.start),str(b.end)))
        pair_id=hashlib.sha256(pair_key.encode()).hexdigest()
        pairs.append(dict(pair_id=pair_id,group=g,display_first="left" if int(pair_id[:2],16)%2==0 else "right",
                          left=describe(a,maps),right=describe(b,maps)))
    if len(used)!=2*len(pairs):raise ValueError("원곡 재사용")
    for group in ("LN_fixed","LN_isomorphic","press_isomorphic","press_fixed"):
        group_rows=[(a,b) for g,a,b in chosen if g==group]
        if not group_rows:summary[group]={"pairs":0,"candidate_family_pairs":len(ready[group])};continue
        same_diff=[];adj_diff=[]
        for a,b in group_rows:
            for m in maps.values():
                pa=physical(a,m);pb=physical(b,m)
                same_diff.append(pa["same_hand_exchange"]-pb["same_hand_exchange"])
                adj_diff.append(pa["adjacent_digit_exchange"]-pb["adjacent_digit_exchange"])
        def directions(v):return dict(lower=sum(x<0 for x in v),equal=sum(x==0 for x in v),higher=sum(x>0 for x in v))
        summary[group]=dict(pairs=len(group_rows),candidate_family_pairs=len(ready[group]),
            rows_per_voice=dict(Counter(a.n for a,b in group_rows)),projection=dict(Counter(a.voice for a,b in group_rows)),
            pair_same_existing_fold=sum(a.fold==b.fold for a,b in group_rows),
            duration_ratio_percent=metrics([100*ratio(a.end-a.start,b.end-b.start) for a,b in group_rows]),
            full_key_head_difference=metrics([abs(a.heads-b.heads) for a,b in group_rows]),
            bpm_ratio_percent=metrics([100*ratio(a.bpm,b.bpm) for a,b in group_rows]),
            whole_adjacent_rehit_diff=metrics([sum((x[1]&y[1]).bit_count() for x,y in zip(a.all_rows,a.all_rows[1:]))
                    -sum((x[1]&y[1]).bit_count() for x,y in zip(b.all_rows,b.all_rows[1:])) for a,b in group_rows]),
            same_hand_exchange_difference_over_layout_devices=directions(same_diff),
            adjacent_digit_exchange_difference_over_layout_devices=directions(adj_diff))
    result=dict(source=src,pairs=len(pairs),expanded_families=len(used),
                protected_or_external_family_overlap=0,max_pairs=cap,by_group=summary,
                raw_window_candidates=len(wins),read_personal_or_role_labels=False,fits=0)
    (out/"pairs.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False,separators=(",",":"))+"\n" for r in pairs))
    result["pairs_sha256"]=digest(out/"pairs.jsonl")
    (out/"summary.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("out",type=Path)
    print(build(**vars(p.parse_args()))["pairs"])
