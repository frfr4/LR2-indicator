"""User-directed balance gates on the repaired-source native matrix."""
from collections import defaultdict
import numpy as np
from balance_qp import predict,prior
from metrics import AXES,TARGETS,EPS,spread
from controls import CANONICAL_POSITIVES


def assess(data,beta):
    rows=data["controls"];n=len(beta)
    x=np.array([r["features14"][:n] for r in rows]);base=np.array([r["legacy_baseline8"] for r in rows])
    candidate,new=predict(base,x,np.array(beta));old=np.array([r["legacy_raw_JCT"] for r in rows])
    source=np.array([r["raw_JCT"] for r in rows]);groups=defaultdict(list);fail=[]
    for i,r in enumerate(rows):groups[(r["id"],r["layout"],r["device"])].append(i)
    speed={AXES[j]:{"pairs":0,"legacy_raw_drops":0,"source_raw_drops":0,"candidate_raw_drops":0,
                     "legacy_display_drops":0,"candidate_display_drops":0,"new_or_worsened_raw":0,"new_or_worsened_display":0,
                     "legacy_max_raw_drop":0.,"candidate_max_raw_drop":0.} for j in TARGETS}
    for _,indices in groups.items():
        indices=sorted(indices,key=lambda i:rows[i]["rate"])
        if [rows[i]["rate"] for i in indices]!=[.98,1.,1.02]:raise ValueError("Incomplete repaired-source speed matrix")
        for a,b in zip(indices,indices[1:]):
            for k,j in enumerate(TARGETS):
                r=speed[AXES[j]];r["pairs"]+=1
                before=max(0.,old[a,k]-old[b,k]);after=max(0.,new[a,k]-new[b,k])
                bd=max(0.,base[a,j]-base[b,j]);ad=max(0.,candidate[a,j]-candidate[b,j])
                r["legacy_raw_drops"]+=int(before>EPS);r["source_raw_drops"]+=int(source[a,k]>source[b,k]+EPS)
                r["candidate_raw_drops"]+=int(after>EPS);r["legacy_display_drops"]+=int(bd>EPS);r["candidate_display_drops"]+=int(ad>EPS)
                r["new_or_worsened_raw"]+=int(after>before+EPS);r["new_or_worsened_display"]+=int(ad>bd+EPS)
                r["legacy_max_raw_drop"]=max(r["legacy_max_raw_drop"],before);r["candidate_max_raw_drop"]=max(r["candidate_max_raw_drop"],after)
    j=speed["JACK"]
    if j["candidate_raw_drops"] or j["candidate_display_drops"]:fail.append({"gate":"JACK_no_raw_or_display_speed_drop",**j})
    positive={}
    for k,j in enumerate(TARGETS):
        use=np.array([r["id"] in CANONICAL_POSITIVES[AXES[j]] for r in rows]);valid=use&(old[:,k]>EPS)
        lost=int((valid&(new[:,k]<=EPS)).sum())
        positive[AXES[j]]={"conditions":int(use.sum()),"baseline_positive":int(valid.sum()),"lost_positive":lost,
                          "baseline_zero":int((use&(old[:,k]<=EPS)).sum()),"candidate_zero":int((use&(new[:,k]<=EPS)).sum())}
        if lost:fail.append({"gate":"canonical_real_input_positive_"+AXES[j],"lost":lost})
    negative=np.array([r["id"] in ("disjoint_chords","disjoint_plus_remote_single") for r in rows])
    false_jack=int((new[negative,0]>EPS).sum())
    if false_jack:fail.append({"gate":"no_singleton_or_disjoint_false_JACK","conditions":false_jack})
    neutral=[]
    for r in rows:
        if r["id"] not in data["neutral_guard_ids"]:continue
        if r["legacy_normal_raw_JCT"] is None:raise ValueError("Missing fixed neutral reference")
        _,raw=predict(np.zeros((1,8)),np.array([r["normal_features14"][:n]]),np.array(beta))
        neutral.append(raw[0]-np.array(r["legacy_normal_raw_JCT"]))
    if len(neutral)!=72:raise ValueError("Normal-TOTAL safeguard denominator changed")
    neutral=np.array(neutral)
    for k,j in enumerate(TARGETS):
        raised=int((neutral[:,k]>EPS).sum())
        if raised:fail.append({"gate":"normal_TOTAL_guard_no_increase_"+AXES[j],"conditions":raised})
    return {"conditions":len(rows),"speed":speed,"unique_native_speed_pairs_per_axis":len(rows)//3,
            "two_hardware_inputs_pooled_for_each_runtime_condition":True,
            "CHORD_TECH_speed_changes_are_reported_not_hidden_extra_balance_gates":True,
            "canonical_positives":positive,"pure_negative_JACK_conditions":int(negative.sum()),"false_positive_JACK":false_jack,
            "neutral_guard_conditions":72,"neutral_guard_delta":{AXES[j]:spread(neutral[:,k]) for k,j in enumerate(TARGETS)},
            "neutral_guard_increases":{AXES[j]:int((neutral[:,k]>EPS).sum()) for k,j in enumerate(TARGETS)},
            "failures":fail,"passed":not fail}
