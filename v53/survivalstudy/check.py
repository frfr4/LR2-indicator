"""동결 HARD 1161의 C++ 예측과 원본 및 합성 TOTAL 인접 조건을 다시 계산한다."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"fingering"))
import gauge_controls


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ["prepared","private","samples","binary","out"]:cli.add_argument(name,type=Path)
    cli.add_argument("--neutral",action="store_true")
    args=cli.parse_args()
    w=json.loads((args.private/"weights.json").read_text())
    decision=json.loads((args.private/"frozen.json").read_text())
    if decision["choice"]!=(1515 if args.neutral else 1161):raise ValueError("전용 C++ 검산 후보와 실제 선택 다름")
    cols=["mx","sx","mz","sz","beta","gamma"]
    weights=args.private/"native-weights.txt"
    weights.write_text("\n".join(" ".join(format(v,".17g") for v in w[k]) for k in cols)+"\n")
    predicted=args.private/("candidate.tsv" if decision["eligible_for_heldout"] else "native_comparison.tsv")
    if hashlib.sha256(predicted.read_bytes()).hexdigest()!=decision["prediction_sha256"]:
        raise ValueError("후보 변경됨")
    with (args.private/("1.tsv" if args.neutral else "timeline.tsv")).open("rb") as src:
        out=subprocess.check_output([args.binary,weights],stdin=src,text=True)
    rows=[r.split() for r in out.splitlines()]
    delta=np.array([float(r[1]) for r in rows])
    guess=np.loadtxt(predicted,skiprows=1,usecols=2)
    baseline=np.loadtxt(args.prepared/"native_s.tsv",usecols=2)
    if [r[0] for r in rows]!=list(np.loadtxt(predicted,skiprows=1,usecols=0,dtype=str)):raise ValueError("차분 순서 불일치")
    err=np.abs(baseline+delta-guess)
    if len(err)!=2835 or err.max()>1.e-9: raise ValueError("C++ 수치 불일치")
    with tempfile.TemporaryDirectory(dir=args.private) as tmp:
        directory=Path(tmp)
        real=sorted(args.samples.glob("*.bms"))
        if len(real)!=6:raise ValueError("필수 원채보 6개 필요")
        fixtures=[*real]
        for n in (16,20,29,30,44,45,59,60,124,125,249,250,499,500,999,1000,1001):
            bms=directory/("notes_"+str(n)+".bms")
            bms.write_bytes(gauge_controls.check_m.controls_f.bms([(120+12*i,1<<(i%7)) for i in range(n)]))
            fixtures.append(bms)
        for label,steps in [("front",(6,24)),("end",(24,6)),("even",(15,15))]:
            ev=[];tick=120
            for i in range(600):
                ev.append((tick,(3,5,6,9)[i%4]))
                tick+=steps[int(i>=300)]
            bms=directory/(label+".bms")
            bms.write_bytes(gauge_controls.check_m.controls_f.bms(ev))
            fixtures.append(bms)
        sweep=subprocess.check_output([args.binary,weights,*fixtures],text=True)
    tests=list(csv.DictReader(io.StringIO(sweep),delimiter="\t"))
    stats={key:0 for key in ("pairs","equal_damage","equal_damage_changes","S_reversals","candidate_reversals")}
    worst=0.;largest_change=0.;violations=[]
    for a,b in zip(tests,tests[1:]):
        if a["case"]!=b["case"]:continue
        stats["pairs"]+=1
        if float(a["poor"])==float(b["poor"]):
            stats["equal_damage"]+=1
            stats["equal_damage_changes"]+=abs(float(a["candidate"])-float(b["candidate"]))>1.e-8
        stats["S_reversals"]+=float(b["base"])>float(a["base"])+1.e-8
        step=float(b["candidate"])-float(a["candidate"])
        stats["candidate_reversals"]+=step>1.e-8
        worst=max(worst,step)
        change=abs(step-(float(b["base"])-float(a["base"])))
        largest_change=max(largest_change,change)
        if step>1.e-8:
            violations.append([a["case"],a["heads"],a["TOTAL"],b["TOTAL"],a["poor"],b["poor"],
                              a["base"],b["base"],a["candidate"],b["candidate"]])
    stats.update(maximum_S_relative_step_change=largest_change,maximum_reversal=worst,clocks=len(err),maximum_python_cpp_error=float(err.max()),
                 rounded_mismatch=int(np.sum(np.rint(100*guess)!=np.rint(100*(baseline+delta)))))
    if stats["pairs"]!=1401 or stats["S_reversals"] or stats["equal_damage_changes"]:raise ValueError(stats)
    args.out.mkdir(exist_ok=True,parents=True)
    if args.neutral and (stats["candidate_reversals"] or largest_change>1.e-8):
        raise ValueError(stats)
    with (args.out/"total_reversals.tsv").open("w",encoding="utf8") as f:
        writer=csv.writer(f,delimiter="\t",lineterminator="\n")
        writer.writerows([["case","heads","total_a","total_b","poor_a","poor_b","S_a","S_b","candidate_a","candidate_b"],*violations])
    (args.out/"native.json").write_text(json.dumps(stats,indent=2,sort_keys=True)+"\n")
    print(json.dumps(stats),flush=True)


if __name__=="__main__":main()
