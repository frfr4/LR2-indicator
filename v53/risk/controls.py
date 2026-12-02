"""Paired native controls for a fixed hand, judgment position and counterfactual #TOTAL."""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import tempfile
from pathlib import Path

from input_tables import write_rows
from controls_fixture import fixture


def run(exe,out):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);keys={}
        for name,data in fixture().items():
            k=hashlib.md5(data).hexdigest();keys[k]=name;(root/(k+".bms")).write_bytes(data)
        result=subprocess.run([str(exe.resolve()),*map(str,sorted(root.glob("*.bms")))],capture_output=True,text=True,check=True)
    rows=list(csv.DictReader(io.StringIO(result.stdout),delimiter="\t"))
    items={(keys[r["md5"]],r["device"],r["center_hand"],r["scratch_hand"]):r for r in rows}
    def val(name,col,device="keyboard",c="0",s="0"):return float(items[name,device,c,s][col])
    def close(x,y):return abs(x-y)<1.e-5
    modes=[(d,c,s) for d in ("keyboard","platter") for c in ("0","1") for s in ("0","1")]
    checks={
        "same_count_same_timing":val("one_hand","heads")==val("alternating","heads")==320,
        "one_hand_more_work":all(val("one_hand","peak_hand_work",*m)>val("alternating","peak_hand_work",*m) for m in modes),
        "sustained_reuse_more_work":all(val("jack","peak_hand_work",*m)>val("alternating","peak_hand_work",*m) for m in modes),
        "shorter_release_higher_work":all(val("short_release","peak_hand_work",*m)>val("long_release","peak_hand_work",*m) for m in modes),
        "total_preserves_physical_work":all(close(val("low_total","peak_hand_work",*m),val("high_total","peak_hand_work",*m)) for m in modes),
        "total_preserves_default_simulation":all(close(val("low_total","default_"+g+"_capacity",*m),val("high_total","default_"+g+"_capacity",*m)) for m in modes for g in ("easy","hard")),
        "low_total_increases_easy_required_capacity":all(val("low_total","easy_capacity",*m)>val("high_total","easy_capacity",*m) for m in modes),
        "low_total_increases_hard_required_capacity":all(val("low_total","hard_capacity",*m)>val("high_total","hard_capacity",*m) for m in modes),
        "same_misses_late_cost_more_easy":all(val("high_total","early_easy_end",*m)>val("high_total","late_easy_end",*m) for m in modes),
        "platter_outer_keys_add_work":val("scratch","peak_hand_work","platter")>val("scratch","peak_hand_work","keyboard"),
        "mirror_swap_hands":all(close(val("one_hand","peak_hand_work",dev,c,s),val("mirror","peak_hand_work",dev,str(1-int(c)),str(1-int(s)))) for dev,c,s in modes),
        "no_scratch_device_invariant":all(close(val("alternating","peak_hand_work","platter",c,s),val("alternating","peak_hand_work","keyboard",c,s)) for c in ("0","1") for s in ("0","1"))}
    (out/"hand-controls.json").write_text(json.dumps(checks,indent=2)+"\n")
    write_rows(out/"hand-controls.tsv",["case",*rows[0]],([keys[r["md5"]],*r.values()] for r in rows))
    if not all(checks.values()):raise ValueError(checks)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("exe",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();run(a.exe,a.out)
