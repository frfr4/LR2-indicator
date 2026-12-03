"""Matched seven-key BMS controls for the requested four keyboard meanings and the other radar axes."""
import argparse
import csv
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "compound"))
from controls import bms


def cases():
    cycle = (1, 8, 2, 16, 4, 32, 64)
    jump = (3, 16, 36, 8, 65, 2, 24, 64)
    hand = (7, 16, 104, 2, 21, 32, 74, 1)
    def seq(masks, step=12, n=288):
        return [(120+i*step, masks[i%len(masks)]) for i in range(n)]
    jack = seq((1,))
    stream = seq(cycle)
    mixed = seq(hand)
    change = seq((3,5,3,9))
    return {
        "regular_single_stream": bms(stream),
        "jumpstream": bms(seq(jump)), "handstream": bms(mixed),
        "single_jack": bms(jack), "fixed_chordjack": bms(seq((3,))),
        "changing_chordjack": bms(change),
        "spread_chords_no_shared_key": bms(seq((3,12,48))),
        "jumpstream_plus_deck": bms([(t,k|(128 if i%2==0 else 0)) for i,(t,k) in enumerate(seq(jump))]),
        "scratch_only": bms(seq((128,))), "mirror_changing_chordjack": bms([(t,int(f"{m:07b}"[::-1],2)) for t,m in change]),
        "same_jack_with_breaks": bms([(t+(i//36)*480,m) for i,(t,m) in enumerate(jack)]),
        "handstream_plus_jack_later": bms(mixed+[(t+4000,m) for t,m in jack]),
        "faster_jack": bms(seq((1,),8)),
        "single_75ms_jack": bms(seq((1,),3,4)), "137s_jack": bms(seq((1,),6,2750)),
        "real_scroll_change": bms(stream)+b"#BPM01 90\n#00508:01\n",
    }


def run(exe,out):
    with tempfile.TemporaryDirectory() as td:
        paths = {}
        for name,data in cases().items():
            md=hashlib.md5(data).hexdigest()
            path=Path(td)/(md+".bms")
            path.write_bytes(data)
            paths[md]=(path,name)
        lines=subprocess.check_output([str(exe.resolve()),*(str(p) for p,_ in paths.values())],text=True).splitlines()
    axes="NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN".split()
    by_case={}
    with out.open("w") as f:
        writer=csv.writer(f,delimiter="\t",lineterminator="\n")
        writer.writerow(["case","md5",*axes])
        for line in lines:
            md,*values=line.split("\t")
            name=paths[md][1]
            writer.writerow([name,md,*values])
            by_case[name]=dict(zip(axes,map(float,values)))
    expected={"regular_single_stream":"DELAY","jumpstream":"NOTES","handstream":"NOTES",
              "spread_chords_no_shared_key":"NOTES","single_jack":"JACK","fixed_chordjack":"CHORD",
              "changing_chordjack":"CHORD","mirror_changing_chordjack":"CHORD","scratch_only":"SCRATCH",
              "single_75ms_jack":"JACK","137s_jack":"JACK"}
    for name,winner in expected.items():
        scores=by_case[name]
        assert scores[winner]>0 and scores[winner]==max(scores.values()),name
    assert by_case["fixed_chordjack"]["JACK"]==by_case["regular_single_stream"]["CHORD"]==0
    assert by_case["real_scroll_change"]["SOF-LAN"]>by_case["regular_single_stream"]["SOF-LAN"]==0
    assert by_case["faster_jack"]["JACK"]>by_case["single_jack"]["JACK"]
    assert by_case["single_jack"]["STAMINA"]>by_case["same_jack_with_breaks"]["STAMINA"]
    compound=by_case["jumpstream_plus_deck"]
    assert min(compound["NOTES"],compound["SCRATCH"])>=.8*max(compound.values())
    assert by_case["jumpstream"]["SCRATCH"]==0 and compound["SCRATCH"]>0


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args();run(a.exe,a.output)
