"""Matched native BMS controls for density, finger reuse, grip, timing, recovery and equipment."""
import argparse
import csv
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"research"))
from cohort import REPO, keyed
from demand import GROUPS, actions
from capacity import predict


def body(masks,gaps,n=320,rest=False,reverse=False):
    # 192 ticks to a 4/4 measure at BPM 150. Only masks/gaps/rest differ.
    events={};tick=0
    for i in range(n):
        mask=masks[i%len(masks)]
        for k,ch in enumerate(("11","12","13","14","15","18","19","16")):
            bit=(6-k if reverse and k<7 else k)
            if (mask>>bit)&1:
                bar,at=divmod(tick,192)
                row=events.setdefault((bar+1,ch),["00"]*192);row[at]="01"
        tick+=gaps[i%len(gaps)]
        if rest and i%40==39:tick+=1440
    header=["#PLAYER 1","#TITLE Synthetic motion","#BPM 150","#RANK 2","#TOTAL 400","#WAV01 sample.wav"]
    return ("\n".join([*header,*[f"#{bar:03}{channel}:"+''.join(row) for (bar,channel),row in sorted(events.items())]])+"\n").encode()


def measured_cases(headers):
    stream=[1,2,4,8,16,32,64]
    cases={"stream":body(stream,[12]),"jack":body([1],[12]),"fixed":body([3],[12]),
           "changing":body([3,5,3,9],[12]),"fast_jack":body([1],[8]),
           "stagger":body(stream,[4,20]),"rested":body(stream,[12],rest=True),
           "scratch":body([v|128 for v in stream],[12]),
           "mirror":body([3,5,3,9],[12],reverse=True)}
    names=list(cases)
    with tempfile.TemporaryDirectory() as d:
        temp=Path(d); ids=[]
        for data in cases.values():
            k=hashlib.md5(data).hexdigest();ids.append(k);(temp/(k+".bms")).write_bytes(data)
        (temp/"keys").write_text("\n".join(ids)+"\n")
        shutil.copyfile(REPO/"v53/export53.cpp",temp/"export.cpp")
        subprocess.run(["c++","-O2","-std=c++17","-I"+str(headers),str(temp/"export.cpp"),"-o",str(temp/"export")],check=True)
        subprocess.run([str(temp/"export"),str(temp/"keys"),str(temp),str(temp/"results")],check=True)
        rows=keyed((temp/"results").read_text().splitlines())
    return names,np.array([rows[k] for k in ids],float)


def run(headers,model_path,out):
    names,m=measured_cases(headers)
    artifacts=json.loads(model_path.read_text())
    labels,groups,kb,deck=actions(m)
    assert labels==artifacts["features"]
    by={n:i for i,n in enumerate(names)}
    def rate(n,label):return kb[by[n],labels.index(label)]
    checks={
        "same_input_rate":rate("jack","busier_hand_4s")==rate("stream","busier_hand_4s"),
        "same_finger_reuse":rate("jack","same_finger_reuse_4s")>rate("stream","same_finger_reuse_4s"),
        "faster_repeat":rate("fast_jack","restrike_chains")>rate("jack","restrike_chains"),
        "fixed_vs_changing_grip":rate("fixed","grip_changes_4s")==0.<rate("changing","grip_changes_4s"),
        "stagger_vs_stream":rate("stagger","separated_onsets")>rate("stream","separated_onsets"),
        "break_allows_recovery":rate("rested","work_after_recovery")<rate("stream","work_after_recovery"),
        "mirrored_grip_measure":np.allclose(kb[by["mirror"]],kb[by["changing"]],rtol=1e-7,atol=1.e-7),
        "device_invariant_without_scratch":np.array_equal(kb[by["stream"]],deck[by["stream"]]),
        "device_difference_with_scratch":deck[by["scratch"],labels.index("scratch_and_keys_4s")]>rate("scratch","scratch_and_keys_4s"),
        "keyboard_motion_preserved_when_scratch_added":np.allclose(kb[by["stream"],groups!="SCRATCH"],kb[by["scratch"],groups!="SCRATCH"])}
    if not all(checks.values()):raise ValueError({k:bool(v) for k,v in checks.items()})
    result={"mechanical_controls":{k:bool(v) for k,v in checks.items()},"fitted_controls":{}}
    with out.open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f,delimiter="\t",lineterminator="\n")
        writer.writerow(["case","gauge","device","threshold",*GROUPS])
        for gauge,model in artifacts["models"].items():
            for device,(threshold,axis) in zip(("keyboard","platter"),predict((kb,deck),groups,model["action_model"])):
                for name,r,row in zip(names,threshold,axis):writer.writerow([name,gauge,device,f"{r:.5f}",*np.round(row,5)])
                def load(n,g):return axis[by[n],GROUPS.index(g)]
                result["fitted_controls"][gauge+"_"+device]=dict(
                    jack_vs_stream=bool(load("jack","JACK")>load("stream","JACK")),
                    changing_vs_fixed=bool(load("changing","CHORD")>load("fixed","CHORD")),
                    precise_timing=bool(load("stagger","DELAY")>load("stream","DELAY")),
                    continuous_vs_break=bool(load("stream","STAMINA")>load("rested","STAMINA")),
                    faster_jack_harder=bool(threshold[by["fast_jack"]]>threshold[by["jack"]]),
                    scratch_adds_demand=bool(threshold[by["scratch"]]>threshold[by["stream"]]))
    out.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("headers","model","out"):p.add_argument(name,type=Path)
    args=p.parse_args();run(args.headers.resolve(),args.model,args.out)
