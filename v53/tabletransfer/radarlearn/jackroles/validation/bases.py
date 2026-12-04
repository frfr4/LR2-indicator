"""합성 원본에서 S의 원속 3축과 여섯 배치의 98/100/102% 반올림 전 JACK을 확보한다."""
import argparse
import io
from pathlib import Path
import subprocess

import numpy as np

from clocks import paths_for


def build(private, jack_probe, base_probe):
    work=private/"jackroles-20261204/validation"
    paths,_,_,controls,legacy,_,_=paths_for(private)
    ids=sorted(controls | set(legacy.values()))
    lines="".join(str(paths[k])+"\n" for k in ids)
    data=subprocess.check_output([jack_probe,"six"],input=lines,text=True)
    import csv
    jack=list(csv.DictReader(io.StringIO(data),delimiter="\t"))
    assert len(jack)==len(ids)*6 and [r["md5"] for r in jack[::6]]==ids
    all_jack=np.array([[float(r[c]) for c in ("slow","base","fast")] for r in jack]).reshape(len(ids),6,3)
    lines="".join(f"{k} {paths[k]} -1 -1\n" for k in ids)
    raw=subprocess.check_output([base_probe],input=lines,text=True)
    values=[line.split("\t") for line in raw.splitlines()]
    if values and values[0][0]=="md5":
        values=values[1:]
    assert [r[0] for r in values]==ids
    axes=np.array([[float(r[1]),float(r[3]),float(r[2])] for r in values])
    if np.max(np.abs(axes[:,-1]-all_jack[:,0,1]))>1e-8:
        raise ValueError("두 원시 S JACK 재생기가 다름")
    np.savez_compressed(work/"s-synthetic.npz",md5=ids,axes=axes,speed=all_jack)
    print("신규·기존 합성 원속 3축과 배속 JACK",len(ids))


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("private",type=Path)
    a.add_argument("jack_probe",type=Path)
    a.add_argument("base_probe",type=Path)
    x=a.parse_args()
    build(x.private.resolve(),x.jack_probe.resolve(),x.base_probe.resolve())
