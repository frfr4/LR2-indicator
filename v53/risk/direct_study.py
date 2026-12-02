"""Validate hand and error-cost signals from exact native replay, accounting for outlier enrichment."""
import argparse
import collections
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from audit import Data
from input_tables import R,read_rows,write_rows

def run(path,out):
    d=Data();c=d.c;rows=read_rows(path)
    native=collections.defaultdict(list)
    for r in rows:native[r["md5"]].append(r)
    cohort={r["md5"]:r for r in read_rows(R/"native-cohort.tsv")}
    assert set(native)=={md for md,r in cohort.items() if r["available"]=="1"}
    lookup={md:i for i,md in enumerate(c.keys)}
    names=("peak_hand_work","local_easy_end","local_hard_min","default_local_easy_end","default_local_hard_min",
           "early_easy_end","late_easy_end","easy_capacity","hard_capacity","default_easy_capacity",
           "default_hard_capacity","perfect_tail_easy_capacity","perfect_tail_hard_capacity")
    pos={k:i for i,k in enumerate(names)}
    mds=sorted(native);idx=np.array([lookup[md] for md in mds])
    observed=d.s("observed_players")[idx];info={};output=[]
    views={}
    header_fields={k:d.g(k) for k in ("heads","total","default_total")}
    for device in ("keyboard","platter"):
        arr=[]
        for md,i in zip(mds,idx):
            subset=[r for r in native[md] if r["device"]==device]
            assert len(subset)==4 and len({(r["center_hand"],r["scratch_hand"]) for r in subset})==4
            assert all(round(float(subset[0][k]))==round(values[i]) for k,values in header_fields.items())
            arr.append([[float(r[k]) for k in names] for r in subset])
        views[device]=np.array(arr)
    for device,a in views.items():
        mid=np.median(a,axis=1);delta=np.ptp(a,axis=1)
        def col(name):return mid[:,pos[name]]
        cases={}
        for name,take in (("all",np.ones(len(idx),bool)),("outliers",d.high[idx]&(abs(d.error[idx])>100)),
                          ("controls",np.isin(mds,[r["control"] for r in read_rows(R/"paired-charts.tsv")]))):
            diff=col("default_local_easy_end")-col("local_easy_end")
            hard=col("default_local_hard_min")-col("local_hard_min")
            cases[name]=dict(charts=int(take.sum()),actual_easy_end_worse_1pp=int((take&(diff>1)).sum()),
                actual_hard_min_worse_1pp=int((take&(hard>1)).sum()),
                actual_hard_failed_default_survived=int((take&(col("local_hard_min")<2)&(col("default_local_hard_min")>=2)).sum()),
                actual_easy_failed_default_passed=int((take&(col("local_easy_end")<80)&(col("default_local_easy_end")>=80)).sum()))
        info[device]={"counterfactuals":cases,"heldout":{}}
        for g,j in (("easy",12),("hard",11)):
            truth=d.s("walkure_"+g)[idx];base=c.base[idx,j];scope=np.isfinite(truth)&(truth>=3)&(truth<=26)&~d.caution[idx]
            fit=scope&(c.split[idx]=="development")
            test=scope&np.array([c.reference.get(md,{}).get("group")=="held-out" for md in mds])
            pop=test&(observed>=1000)
            motor=np.column_stack((base,np.log1p(col("default_"+g+"_capacity")),np.log1p(col("peak_hand_work")),
                                   np.log1p(delta[:,pos["peak_hand_work"]])))
            actual=col(g+"_capacity");nominal=col("default_"+g+"_capacity")
            cost=col("default_local_easy_end")-col("local_easy_end") if g=="easy" else col("default_local_hard_min")-col("local_hard_min")
            gauge=np.column_stack((np.log1p(actual)-np.log1p(nominal),cost/100.,
                        (actual-col("perfect_tail_"+g+"_capacity"))/np.maximum(1.,actual)))
            scores={}
            for tag,x in (("baseline",None),("fixed_hand",motor),("fixed_hand_plus_gauge",np.column_stack((motor,gauge)))):
                pred=base
                if x is not None:
                    model=make_pipeline(StandardScaler(),Ridge(alpha=25.))
                    model.fit(x[fit],truth[fit]-base[fit],ridge__sample_weight=np.minimum(observed[fit]/1000,1.))
                    pred=base+model.predict(x)
                err=abs(pred[pop]-truth[pop])
                scores[tag]=dict(n=len(err),mean_abs=round(float(err.mean()),4),median_abs=round(float(np.median(err)),4),
                                 p90_abs=round(float(np.quantile(err,.9)),4))
            info[device]["heldout"][g]=dict(training=int(fit.sum()),metrics=scores)
        for z,(md,i) in enumerate(zip(mds,idx)):
            output.append([md,device,c.titles[i],int(observed[z]),d.gauge[i]["total"],d.gauge[i]["default_total"],
                           *np.round(mid[z],4),round(delta[z,pos["peak_hand_work"]],3)])
    (out/"hand-gauge-validation.json").write_text(json.dumps(info,indent=2)+"\n")
    write_rows(out/"hand-impact.tsv.gz",["md5","device","title","observed_players","total","default_total",*names,"layout_peak_spread"],output)

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("source",type=Path);p.add_argument("out",type=Path)
    a=p.parse_args();run(a.source,a.out)
