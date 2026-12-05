"""Fixed physical contrast metrics reused from v55, before v56 model fitting.

These functions evaluate raw observations supplied by the current runner.
They do not claim that any v56 optimizer call has already completed.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import numpy as np

import metrics as training
from contracts import finite_array,require_ids,require_family_folds,require_prediction_bundle

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
EPS=1.e-9
LAYOUTS=("1234567","7654321","1357246","6427531","1324657","7564231")
DEVICES=("keyboard","controller")
RATES=(.98,1.,1.02)
ZERO=("single_js_order","single_hs_order","single_jack","fixed_pair_chordjack","short_rehit_handoff")
POSITIVE=("jumpstream_2_1","handstream_3_1","wide_chords_2_3")
AMBIGUOUS=("paired_two_note_roll","cyclic_two_note_roll","paired_offset_singles",
           "js_split_near","js_split_offset","hs_split_near","hs_split_offset","hs_then_delay")
SYNTHETIC=set(ZERO+POSITIVE+AMBIGUOUS+("hs_then_blank","hs_then_singles","hs_then_jack","js_plus_scratch"))
QUALIA="3544024ea5deff997deb4ce2ce5dbfc2"
UNDER=("c2ac802983ea02860d72b154b95bb89f","f4e281917921e455059a2c17c9d3cfc7")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def read(path):return json.loads(path.read_text())


def jsonl(path):return [json.loads(x) for x in gzip.open(path,"rt")]


def maximum_error(a,b):
    if np.asarray(a).shape!=np.asarray(b).shape:raise ValueError("Replayed output shape differs")
    value=float(np.max(np.abs(np.asarray(a)-np.asarray(b))))
    if not np.isfinite(value) or value>EPS:raise ValueError("Saved prediction is not reproduced")
    return value


def displayed(raw):return np.floor(raw*100.+.5)/100.


def speed_report(index,values,base_field):
    differences=[];new_inversions=0
    for case,layout,device in itertools.product(sorted({x[0] for x in index}),LAYOUTS,DEVICES):
        for first,last in zip(RATES,RATES[1:]):
            a=index[case,layout,first,device];b=index[case,layout,last,device]
            delta=values[b]-values[a];differences.append(delta)
            old=index.rows[b][base_field]-index.rows[a][base_field]
            new_inversions+=int(delta < -EPS and old >= -EPS)
    return {"adjacent_condition_pairs":len(differences),"decreases":int(sum(d < -EPS for d in differences)),
            "new_inversions_vs_v54":new_inversions,"minimum_change":float(min(differences)),
            "maximum_change":float(max(differences))}


class MatrixIndex(dict):
    def __init__(self,rows):
        super().__init__({(r["case"],r["layout"],r["rate"],r["device"]):i for i,r in enumerate(rows)})
        self.rows=rows


def physical_report(matrix,index,raw):
    view=displayed(raw)
    def positions(cases):return [i for i,r in enumerate(matrix) if r["case"] in cases]
    zero=positions(ZERO);positive=positions(POSITIVE);ambiguous=positions(AMBIGUOUS)
    comparisons={}
    for label,before,after in (("scratch_only_addition","jumpstream_2_1",("js_plus_scratch",)),
                               ("separate_pure_suffix","hs_then_blank",("hs_then_singles","hs_then_jack"))):
        deltas=[];cent=[]
        for a,layout,rate,device in itertools.product(after,LAYOUTS,RATES,DEVICES):
            i=index[before,layout,rate,device];j=index[a,layout,rate,device]
            deltas.append(raw[j]-raw[i]);cent.append(view[j]-view[i])
        comparisons[label]={"pairs":len(deltas),"raw_changes_over_epsilon":int(sum(abs(x)>EPS for x in deltas)),
                            "raw_maximum_absolute_change":float(max(map(abs,deltas))),
                            "display_changes":int(sum(abs(x)>EPS for x in cent))}
    for r in matrix:r["baseline_notes_display"]=r["baseline"][0]
    out={"conditions":len(matrix),"pure_zero":{"conditions":len(zero),"nonzero":int((raw[zero]>EPS).sum()),
        "maximum_raw":float(raw[zero].max())},
        "canonical_positive":{"conditions":len(positive),"not_positive":int((raw[positive]<=EPS).sum()),
                              "minimum_raw":float(raw[positive].min())},
        "unresolved_patterns":{"conditions":len(ambiguous),"positive":int((raw[ambiguous]>EPS).sum()),
                               "not_a_negative_label_or_accuracy_test":True},
        **comparisons,"notes_speed_raw":speed_report(index,raw,"baseline_notes_raw"),
        "notes_speed_display":speed_report(index,view,"baseline_notes_display")}
    out["measured_motion_gates_passed"]=not(out["pure_zero"]["nonzero"] or out["canonical_positive"]["not_positive"]
        or any(comparisons[x]["raw_changes_over_epsilon"] for x in comparisons)
        or out["notes_speed_raw"]["new_inversions_vs_v54"] or out["notes_speed_display"]["new_inversions_vs_v54"])
    return out

