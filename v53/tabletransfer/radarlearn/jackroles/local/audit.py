"""동결한 local 점수를 기존 13형 × 7속도 × 6배치와 고립 재타에서 대조한다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import runpy
import sqlite3
import subprocess

HERE = Path(__file__).resolve().parent


def input_row(path):
    return hashlib.md5(path.read_bytes()).hexdigest() + "\t" + str(path) + "\n"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    parser.add_argument("--baseline",type=Path,required=True,help="baseline_src.cpp 실행 파일")
    opts=parser.parse_args()
    root=opts.private.resolve()/"jackroles-20261204"
    out=root/"local"
    probe=out/"score"
    named=root/"validation/legacy/named"
    paths=sorted(named.glob("*.bms"))
    if len(paths)!=91:raise ValueError("기존 합성 13형 × 7속도 필요")
    raw=subprocess.check_output([probe,"six"],text=True,input="".join(map(input_row,paths)))
    groups={}
    for p,line in zip(paths,raw.splitlines(),strict=True):
        role,bpm=p.stem.rsplit("_",1)
        vals=list(map(float,line.split()[1:]))
        groups.setdefault(role,[]).append((int(bpm),vals[1::3]))
    deltas=[]
    for group in groups.values():
        ordered=sorted(group)
        if len(ordered)!=7 or any(len(r)!=6 for _,r in ordered):raise ValueError("속도·배치 누락")
        for (_,a),(_,b) in zip(ordered,ordered[1:]):deltas.extend(y-x for x,y in zip(a,b))
    if len(deltas)!=468:raise ValueError("속도쌍 누락")
    # 짧은 단일레인을 실제 속도만 바꿔 재생한다. 다음 그룹까지 다른 레인의 재타가 없다.
    tools=runpy.run_path(str(HERE.parents[1]/"jackruns/validation/controls.py"))
    casefolder=out/"isolated"
    casefolder.mkdir(exist_ok=True)
    cases=[]
    for n in (2,3):
        for hz in (12,24):
            for rest in (.5,1.):
                times=[]
                t=480
                for _ in range(20):
                    times.extend(t+i*(480//hz) for i in range(n))
                    t=times[-1]+int(480*rest)
                data=tools["encode"]([(v,"11") for v in times],120)
                md=hashlib.md5(data).hexdigest()
                p=casefolder/(md+".bms");p.write_bytes(data)
                cases.append((n,hz,rest,p))
    packet="".join(input_row(p) for _,_,_,p in cases)
    candidate=subprocess.check_output([probe,"home"],text=True,input=packet).splitlines()
    ref=subprocess.check_output([opts.baseline],text=True,input="".join(input_row(p).strip()+" -1 -1\n" for _,_,_,p in cases)).splitlines()
    controls=[]
    for (n,hz,rest,_),new,old in zip(cases,candidate,ref,strict=True):
        a=new.split();b=old.split();assert a[0]==b[0]
        controls.append(dict(taps=n,hz=hz,rest_s=rest,s_jack=float(b[2]),local_jack=float(a[2])))
    report={"legacy_pairs":len(deltas),"legacy_reversals":sum(x<0 for x in deltas),"legacy_minimum":min(deltas),
            "isolated_short":controls,"isolated_max_difference":max(abs(r["s_jack"]-r["local_jack"]) for r in controls)}
    cases=json.loads((root/"validation/cases.json").read_text())
    original={r["md5"]:r for r in csv.DictReader((root/"validation/synthetic-native.tsv").open(),delimiter="\t")}
    with sqlite3.connect("file:"+str(out/"controls.sqlite")+"?mode=ro",uri=True) as db:
        scores={k:list(map(float,s.split()))[1] for k,s in db.execute("SELECT md,vals FROM results")}
    report["shared_controls"]=[{"case":r["case"],"s_jack_shown":float(original[k]["axis_jack"]),"local_jack":scores[k]}
                                for r in cases for k in [r["md5"]] if r["case"].startswith(("handoff2-","solo_long-","fixed_chord-","rotate_common-","disjoint-","anchored_chord-","handoff3-"))]
    (out/"audit.json").write_text(json.dumps(report,indent=2)+"\n")
    print("기존 468쌍 하락",report["legacy_reversals"],"고립 8조건 최대차",report["isolated_max_difference"])


if __name__=="__main__":
    main()
