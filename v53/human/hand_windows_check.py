"""Exact fixed-hand counterfactuals with matched NPS and known BMS long-note releases."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import tempfile
from pathlib import Path

from controls import body


def channel(channel, ticks):
    row=["00"]*192
    for tick in ticks:row[tick]="01"
    return ("#001"+channel+":"+"".join(row)+"\n").encode()


def run(exe,out):
    one=[1,2,4,2]
    simple=body([1,2],[12],n=20)
    cases={
        "one_hand":body(one,[12]), "both_hands":body([1,16,2,16],[12]),
        "mirror":body(one,[12],reverse=True), "fixed":body([3],[12]),
        "change":body([3,5,3,9],[12]), "key_hold":simple+b"#LNTYPE 1\n"+channel("53",[0,96])+channel("13",[108]),
        "scratch_hold":simple+b"#LNTYPE 1\n"+channel("56",[0,96]), "plain":simple,
    }
    with tempfile.TemporaryDirectory() as directory:
        paths=[]; by={}
        for name,content in cases.items():
            md=hashlib.md5(content).hexdigest();by[md]=name
            path=Path(directory)/(md+".bms");path.write_bytes(content);paths.append(str(path))
        data=subprocess.run([str(exe.resolve()),*paths],capture_output=True,text=True,check=True).stdout
    rows=list(csv.DictReader(io.StringIO(data),delimiter="\t"))
    index={(by[r["md5"]],r["center_key_hand"],r["observed_hand"],int(r["window_s"]),r["measure"]):r for r in rows}
    def row(name,measure,side="left",center="left",span=4):return index[name,center,side,span,measure]
    def amount(name,measure,**kw):return int(row(name,measure,**kw)["count"])
    left=amount("one_hand","key_heads")
    split=amount("both_hands","key_heads")
    gap=float(row("key_hold","key_heads")["min_long_note_release_to_next_same_lane_ms"])
    checks={
        "four_seconds_same_total_heads":left==split+amount("both_hands","key_heads",side="right")==40,
        "same_lane_reuse_schedule":row("one_hand","key_heads")["min_same_lane_onset_interval_ms"]==
            row("both_hands","key_heads",side="right")["min_same_lane_onset_interval_ms"],
        "four_seconds_fixed_hand_peak":left==40 and split==20,
        "mirror_fixed_layout_swaps_hands":all(amount("one_hand",what,span=t)==
            amount("mirror",what,side="right",center="right",span=t)
            for t in (1,4,12) for what in ("key_heads","moving_chord","keys_while_other_fingers_held")),
        "changing_grip":amount("change","moving_chord")>amount("fixed","moving_chord")==0,
        "held_fingers_concurrent_with_other_keys":amount("key_hold","keys_while_other_fingers_held")>
            amount("plain","keys_while_other_fingers_held")==0,
        "known_release_to_same_lane_is_100_ms":abs(gap-100.)<1.e-3,
        "normal_notes_leave_release_unknown":row("plain","key_heads")["min_long_note_release_to_next_same_lane_ms"]=="",
        "scratch_hold_with_other_notes":amount("scratch_hold","keys_during_scratch_hold")>0,
        "scratch_head_with_keys":amount("scratch_hold","same_row_scratch_and_keys")>0,
    }
    report=dict(checks=checks,same_total_4s=left,one_hand_4s=left,alternating_per_hand_4s=split,known_release_ms=gap)
    out.write_text(json.dumps(report,indent=2)+"\n")
    if not all(checks.values()):raise ValueError(report)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("exe",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args();run(a.exe,a.out)
