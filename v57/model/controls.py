"""Native matrix, speed, positive burden, prefix and neutral TOTAL gates."""
from collections import defaultdict
import numpy as np
from metrics import TARGETS,AXES,EPS,finite,spread

CANONICAL_POSITIVES={
    "JACK":("single4","single32","fixed_pair4","fixed_pair32","fixed_four12_8Hz","slow_axis","slow_axis_with_accompaniment"),
    "CHORD":("fixed_pair4","fixed_pair32","fixed_four12_8Hz","disjoint_chords"),
    "TECH":("handoff2","handoff3","tech_no_adjacent_return")}


def target_raw(x,beta):
    x=finite("control physical terms",x);beta=finite("control coefficients",beta,(8,))
    return np.column_stack((x[:,:2]@beta[:2],x[:,2:4]@beta[2:4],x[:,4:]@beta[4:]))


def display(raw):return np.floor(100.*raw+.5)/100.


def evaluate_controls(inputs,beta):
    rows=inputs["rows"];x=finite("matrix features",[r["features8"] for r in rows],(len(rows),8))
    old=finite("matrix baseline",[r["raw_JCT"] for r in rows],(len(rows),3));new=target_raw(x,beta)
    prior=target_raw(x,inputs["prior"])
    original_display=finite("matrix displayed",[[r["baseline8"][j] for j in TARGETS] for r in rows],(len(rows),3))
    baseline_error=float(np.max(np.abs(prior-old)))
    baseline_cents=int(np.count_nonzero(display(prior)!=original_display))
    failures=[]
    if baseline_error>EPS or baseline_cents:
        failures.append({"gate":"native_basis_exact","raw_error":baseline_error,"cent_mismatches":baseline_cents})
    cases=defaultdict(list)
    lookup={}
    for i,r in enumerate(rows):
        key=(r["id"],r["layout"],r["device"])
        cases[key].append(i);lookup[(*key,r["rate"])]=i
    speed={AXES[j]:{"pairs":0,"baseline_raw_drops":0,"candidate_raw_drops":0,
                         "baseline_display_drops":0,"candidate_display_drops":0,"new_or_worsened_raw":0,"new_or_worsened_display":0,
                         "baseline_largest_raw_drop":0.,"candidate_largest_raw_drop":0.} for j in TARGETS}
    for key,indices in cases.items():
        indices=sorted(indices,key=lambda i:rows[i]["rate"])
        if [rows[i]["rate"] for i in indices]!=[.98,1.,1.02]:raise ValueError("Incomplete speed group")
        for a,b in zip(indices,indices[1:]):
            for k,j in enumerate(TARGETS):
                record=speed[AXES[j]];record["pairs"]+=1
                od=max(0.,old[a,k]-old[b,k]);nd=max(0.,new[a,k]-new[b,k])
                oc=max(0.,original_display[a,k]-original_display[b,k]);nc=max(0.,display(new[a])[k]-display(new[b])[k])
                record["baseline_raw_drops"]+=int(od>EPS);record["candidate_raw_drops"]+=int(nd>EPS)
                record["baseline_display_drops"]+=int(oc>EPS);record["candidate_display_drops"]+=int(nc>EPS)
                record["new_or_worsened_raw"]+=int(nd>od+EPS);record["new_or_worsened_display"]+=int(nc>oc+EPS)
                record["baseline_largest_raw_drop"]=max(record["baseline_largest_raw_drop"],od)
                record["candidate_largest_raw_drop"]=max(record["candidate_largest_raw_drop"],nd)
    for axis,record in speed.items():
        failed=(record["candidate_raw_drops"]+record["candidate_display_drops"]) if axis=="JACK" else (record["new_or_worsened_raw"]+record["new_or_worsened_display"])
        if failed:failures.append({"gate":"speed_"+axis,"failures":failed})
    lost_positive=((old>EPS)&(new<=EPS)).sum(0)
    canonical={}
    for k,j in enumerate(TARGETS):
        axis=AXES[j];use=np.array([r["id"] in CANONICAL_POSITIVES[axis] for r in rows])
        valid=use&(old[:,k]>EPS)
        lost=int((valid&(new[:,k]<=EPS)).sum())
        canonical[axis]={"conditions":int(use.sum()),"baseline_positive":int(valid.sum()),
                         "baseline_zero_mechanism_gaps":int((use&~valid).sum()),"lost_valid_positive":lost}
        if lost:failures.append({"gate":"canonical_positive_preservation_"+axis,"lost":lost})
    neutral=[]
    for i,r in enumerate(rows):
        if r["id"] not in inputs["neutral_guard_ids"]:continue
        normal=np.asarray(r["normal_features8"])[None,:]
        reference=np.asarray(r["normal_raw_JCT"])
        baseline=target_raw(normal,inputs["prior"])[0]
        if np.max(np.abs(baseline-reference))>EPS:raise ValueError("Normal TOTAL native reference mismatch")
        proposed=target_raw(normal,beta)[0]
        neutral.append(proposed-reference)
    if len(neutral)!=2*6*2*3:raise ValueError("Missing Heart/Liberte normal-TOTAL guard conditions")
    neutral=np.asarray(neutral)
    for k,j in enumerate(TARGETS):
        n=int((neutral[:,k]>EPS).sum())
        if n:failures.append({"gate":"no_neutral_guard_increase_"+AXES[j],"conditions":n})
    relations=[]
    for relation in inputs.get("relations",[]):
        values=[];lost=0;worsened=0
        for layout in inputs["layouts"]:
            for device in ("keyboard","controller"):
                for rate in (.98,1.,1.02):
                    a=lookup[(relation["base"],layout,device,rate)];b=lookup[(relation["changed"],layout,device,rate)]
                    k=TARGETS.index(AXES.index(relation["axis"]))
                    before=old[b,k]-old[a,k];after=new[b,k]-new[a,k]
                    values.append((before,after))
                    if relation["kind"]=="positive_difference":lost+=int(before>EPS and after<=EPS)
                    elif relation["kind"]=="remote_influence":worsened+=int(abs(after)>abs(before)+EPS)
                    else:raise ValueError("Unknown physical relation")
        relations.append({"name":relation["name"],"kind":relation["kind"],"axis":relation["axis"],"conditions":len(values),
                          "baseline_delta":spread([a for a,b in values]),"candidate_delta":spread([b for a,b in values]),
                          "lost_positive":lost,"worsened_remote":worsened})
        if lost or worsened:failures.append({"gate":relation["name"],"lost_positive":lost,"worsened_remote":worsened})
    return {"conditions":len(rows),"base_originals":len({r["id"] for r in rows}),"layouts":6,"devices":2,"rates":[.98,1.,1.02],
            "native_basis_raw_max_error":baseline_error,"native_basis_cent_mismatches":baseline_cents,
            "speed":speed,"lost_native_positive_conditions":dict(zip((AXES[j] for j in TARGETS),lost_positive.tolist())),
            "all_native_positive_preservation_is_diagnostic_only":True,"canonical_positive_preservation":canonical,
            "neutral_guard_conditions":len(neutral),"neutral_guard_increases":{AXES[j]:int((neutral[:,k]>EPS).sum()) for k,j in enumerate(TARGETS)},
            "neutral_guard_delta":{AXES[j]:spread(neutral[:,k]) for k,j in enumerate(TARGETS)},
            "relations":relations,"failures":failures,"passed":not failures}
