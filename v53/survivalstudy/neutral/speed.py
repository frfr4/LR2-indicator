"""세 배속의 순서 보정 항과 S의 원시 JACK·CHORD 회귀표를 대조한다."""
import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

import train


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("prepared","private","native","speed_table","out"):p.add_argument(name,type=Path)
    a=p.parse_args()
    with np.load(a.prepared/"s_inputs.npz") as d: md=d["md"]
    w=json.loads((a.private/"weights.json").read_text())
    trial=train.Trial(**w["params"])
    data=[]
    for tag in (".98","1","1.02"):
        path=a.private/(tag+".tsv")
        with path.open("rb") as src:
            out=subprocess.check_output([a.native,a.private/"native-weights.txt"],stdin=src,text=True)
        fields=[r.split() for r in out.splitlines()]
        if [r[0] for r in fields]!=list(md):raise ValueError("배속 차분 불일치")
        actual=np.array([float(r[1]) for r in fields])
        X,Z=train.coordinates(train.previous.physical(path,md),trial)
        C,E=train.design((X-w["mx"])/w["sx"],(Z-w["mz"])/w["sz"],trial)
        expected=E@w["beta"]-C@w["gamma"]
        err=np.max(abs(actual-expected))
        if err>1.e-9:raise ValueError("배속 C++ 불일치")
        data.append((actual,float(err)))
    steps=np.diff(np.array([x for x,_ in data]),axis=0)
    # The immutable table is produced by v53/tempo/curve.cpp -DLIVE_TEST on the same clocks.
    if hashlib.sha256(a.speed_table.read_bytes()).hexdigest()!="6619ef45e0bc4dd24bb48f5ba83e52089473655ab18ccac70131ee5c632354ad":
        raise ValueError("기존 레이더 배속 회귀표 해시 불일치")
    if not np.array_equal(np.loadtxt(a.speed_table,dtype=str,usecols=0),md):raise ValueError("레이더 순서 불일치")
    axes=np.loadtxt(a.speed_table,usecols=range(1,7)).reshape(len(md),3,2)
    diff=np.diff(axes,axis=1)
    result=dict(charts=len(md),conditions=len(md)*3,adjacent_pairs=steps.size,
                maximum_cpp_python_error=max(err for _,err in data),
                correction_increases=int((steps>0).sum()),correction_decreases=int((steps<0).sum()),
                correction_equal=int((steps==0).sum()),minimum_delta=float(steps.min()),maximum_delta=float(steps.max()),
                jack_decreases=int((diff[:,:,0]<0).sum()),chord_decreases=int((diff[:,:,1]<0).sum()),
                jack_equal=int((diff[:,:,0]==0).sum()),chord_equal=int((diff[:,:,1]==0).sum()))
    if result["jack_decreases"] or result["chord_decreases"]:raise ValueError(result)
    (a.out/"speed.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result))


if __name__=="__main__":main()
