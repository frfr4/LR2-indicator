"""전체 타건 수·밀도·간격 또는 레인별 횟수를 고정한 7키 실제 BMS 물리 대조."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
OLD = runpy.run_path(str(HERE.parents[1]/"jackruns/validation/controls.py"))
encode, keys, hz_grid = OLD["encode"], OLD["CHANNEL"], OLD["TICKS"]
N = 120


def rotations(*lanes):
    return [sum(1<<k for k in (lanes[i],lanes[(i+1)%len(lanes)])) for i in range(len(lanes))]


def blocks(items, length):
    return [v for v in items for _ in range(length)]


def create(work):
    folder=work/"charts"
    folder.mkdir(parents=True,exist_ok=True)
    results=[]
    def add(name, masks, hz=12, bpm=120, extra=(), total=240, rank=2):
        ticks=[hz_grid+i*(hz_grid//hz) for i in range(len(masks))]
        originals=[(t,keys[j]) for t,m in zip(ticks,masks,strict=True) for j in range(7) if m & (1<<j)]
        raw=encode(originals+list(extra),bpm).replace(b"#TOTAL 240",f"#TOTAL {total}".encode()).replace(b"#RANK 2",f"#RANK {rank}".encode())
        h=hashlib.md5(raw).hexdigest()
        path=folder/(h+".bms")
        if path.exists() and path.read_bytes()!=raw:
            raise ValueError("다른 실물의 식별자 충돌")
        path.write_bytes(raw)
        lane_counts=[sum(bool(m & (1<<j)) for m in masks) for j in range(7)]
        out=dict(case=name,md5=h,hz=hz,bpm=bpm,rows=len(masks),heads=sum(x.bit_count() for x in masks),
                 lane_counts=lane_counts,total=total,rank=rank,extra=len(extra))
        results.append(out)
        return out
    chords=[3,12,48]
    specs={"solo_long":[1],"solo_trill":[1,2],"handoff2":[1,1,2,2],"handoff3":[1,1,1,2,2,2],
           "fixed_chord":[3],"blocks2":blocks(chords,2),"blocks4":blocks(chords,4),
           "rotate_common":rotations(0,1,2,3,4,5),"disjoint":chords,
           "anchored_chord":[3,5,9,17,33,65],"triple_common2":[7,14,28,56,49,35],
           "triple_disjoint":[7,56],"triple_blocks4":blocks([7,56],4),"one_tap":[1]}
    for hz in (6,12,24):
        for title,seq in specs.items():
            masks=[seq[i%len(seq)] for i in range(1 if title=="one_tap" else N)]
            add(title+"-"+str(hz),masks,hz)
        opts=[r for r in results if r["case"] in [s+"-"+str(hz) for s in ("blocks2","blocks4","rotate_common","disjoint")]]
        assert all(r["lane_counts"]==[40]*6+[0] and r["heads"]==240 for r in opts)
    seq=rotations(0,1,2,3,4,5)*(N//6)
    for bpm in (120,240):
        add(f"notation-{bpm}",seq,bpm=bpm)
    t0=hz_grid
    last=t0+(N-1)*(hz_grid//12)+hz_grid//6
    for tag,ext in [("none",[]),("keytap",[(t0,"19")]),("keyln",[(t0,"59"),(last,"59")]),
                    ("scratchtap",[(t0,"16")]),("scratchln",[(t0,"56"),(last,"56")])]:
        add("hold-"+tag,seq,extra=ext)
    for total in (48,49,50,51,100,160,200,240,300,600):
        for rank in (0,2,3):
            add(f"gauge-{total}-{rank}",seq,total=total,rank=rank)
    dest=work/"cases.json"
    dest.write_text(json.dumps(results,indent=2)+"\n")
    print("합성 조건",len(results),"서로 다른 원본",len({r["md5"] for r in results}))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    create(p.parse_args().work.resolve())
