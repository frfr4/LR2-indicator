"""Fit four nonnegative physical-feature models to historical primary relations.

The response is a chart-level ordering constraint, not an absolute NOTES target.
Unchanged axes provide fixed comparison coordinates in the loss only. They are
not features, runtime inputs, subtracted scores, or a final sorting operation.
"""
import argparse
from collections import Counter,defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

os.environ.setdefault("OPENBLAS_NUM_THREADS","1")
os.environ.setdefault("OMP_NUM_THREADS","1")
import numpy as np
from scipy.optimize import minimize
from contracts import finite_array, require_ids, require_primary, require_family_folds

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
AXES=("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")
COLS=(0,1,2,3,4,6)
CHANNELS=("fresh_two","fresh_wide","single_follower","repeated_js","repeated_hs",
          "changing_grip","width_change","sustained_change","hand_chord_fresh",
          "hand_exchange","finger_neighbor","retained_pivot")
STATS=("peak_025","peak_1","root_work","peak_4","root_sustained_work")


def sha(raw):return hashlib.sha256(raw).hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    tmp.replace(path)


def read_jsonl(path):
    return [json.loads(line) for line in gzip.open(path,"rt")]


def pooled(rows):
    groups=defaultdict(list)
    for r in rows:groups[r["id"]].append(r)
    out={}
    for md,r in groups.items():
        if {x["device"] for x in r}!={"keyboard","controller"} or len(r)!=2:
            raise ValueError("Expected exactly two source-layout hardware observations")
        if any(x["layout"]!="1234567" or x["rate"]!=1. for x in r):
            raise ValueError("Expected original source layout and unit speed")
        out[md]=np.mean(finite_array("two-device features",[x["features"] for x in r],(2,60),nonnegative=True),axis=0)
    return out


def primary_mask(rows):
    return require_primary(np.array([[name in r["primary"] for name in AXES] for r in rows],bool),len(rows))


def metrics(scores,primary,families):
    # Historical comparison convention; not an independently calibrated truth.
    scores=finite_array("metric scores",scores,(len(primary),8),nonnegative=True)
    primary=require_primary(primary,len(scores))
    if np.asarray(families).shape!=(len(scores),):raise ValueError("Metric family rows differ")
    skill=scores[:,COLS]
    winner=skill.argmax(1)
    hit=primary[np.arange(len(primary)),winner]
    strong=np.all((skill>=.8*skill.max(1)[:,None]-1.e-9)|~primary,axis=1)
    best_primary=np.max(np.where(primary,skill,-np.inf),axis=1)
    best_other=np.max(np.where(~primary,skill,-np.inf),axis=1)
    regret=np.maximum(0.,best_other-best_primary)/np.maximum(1.,best_primary)
    counts=Counter(families)
    weight=np.array([1./counts[f] for f in families]);weight/=weight.sum()
    return {"charts":len(scores),"families":len(counts),"winner_agreement":int(hit.sum()),
            "all_declared_primary_within80":int(strong.sum()),
            "normalized_order_regret_mean":float(weight@regret),
            "normalized_order_regret_p90":float(np.quantile(regret,.9)),
            "normalized_order_regret_max":float(regret.max())},hit


def group_masks(rows,metadata):
    n=len(rows);primary=primary_mask(rows)
    groups={"all":np.ones(n,bool),"single_primary":primary.sum(1)==1,"multiple_primary":primary.sum(1)>1}
    for i,name in enumerate(AXES):groups["primary_"+name]=primary[:,i]
    known=np.zeros(n,bool)
    for table,records in metadata.items():
        levels={r.get("md5",""):r.get("level") for r in records}
        bounds=((1,8),(9,16),(17,25)) if table=="insane" else ((0,4),(5,8),(9,12))
        for band,(low,high) in zip(("low","middle","high"),bounds):
            def inside(r):
                try:level=int(levels.get(r["md5"]))
                except (ValueError,TypeError):return False
                return low<=level<=high
            groups[table+"_"+band]=np.array([inside(r) for r in rows])
            known|=groups[table+"_"+band]
    groups["source_band_unknown"]=~known
    return groups


def evaluate(scores,rows,groups):
    primary=primary_mask(rows);families=np.array([r["family"] for r in rows])
    report={}
    for group,use in groups.items():
        report[group]=metrics(scores[use],primary[use],families[use])[0] if use.any() else {
            "charts":0,"families":0,"status":"unvalidated_empty_stratum"}
    return report


def fit(x,rows,ridge):
    if np.asarray(x).ndim!=2 or np.asarray(x).shape[1]==0:raise ValueError("Fit features require a nonempty matrix")
    x=finite_array("fit features",x,(len(rows),np.asarray(x).shape[1]),nonnegative=True)
    primary=primary_mask(rows)
    baseline=finite_array("fit baseline",[r["baseline"] for r in rows],(len(rows),8),nonnegative=True)[:,COLS]
    finite_array("ridge",[ridge],(1,),nonnegative=True)
    positive=primary[:,0]
    bound=np.zeros(len(rows))
    for i in range(len(rows)):
        selected=(~primary[i]) if positive[i] else primary[i]
        selected[0]=False
        bound[i]=max(1.,float(baseline[i,selected].max()))
    sign=np.where(positive,1.,-1.)
    counts=Counter(r["family"] for r in rows)
    weight=np.array([1./counts[r["family"]] for r in rows]);weight/=weight.sum()
    scale=np.sqrt(np.mean(x*x,axis=0));scale=np.where(scale>1.e-12,scale,1.)
    a=(100.*x/scale)/bound[:,None]
    finite_array("scaled fit features",a,x.shape,nonnegative=True)
    def objective(coefficient):
        finite_array("optimizer coefficient",coefficient,(x.shape[1],),nonnegative=True)
        residual=np.maximum(0.,.01-sign*(a@coefficient-1.))
        loss=float(weight@(residual*residual)+ridge*np.mean(coefficient*coefficient))
        gradient=-2.*a.T@(weight*residual*sign)+2.*ridge*coefficient/len(coefficient)
        finite_array("objective",[loss],(1,),nonnegative=True)
        finite_array("gradient",gradient,(x.shape[1],))
        return loss,gradient
    result=minimize(objective,np.zeros(x.shape[1]),method="L-BFGS-B",jac=True,
                    bounds=[(0.,None)]*x.shape[1],options={"maxiter":20000,"ftol":1.e-13,"gtol":1.e-9,"maxls":60})
    if not result.success:
        raise ValueError("Ranking optimizer failed: "+str(result.message))
    coefficient=100.*result.x/scale
    finite_array("fitted coefficient",coefficient,(x.shape[1],),nonnegative=True)
    return coefficient,{"objective":float(result.fun),"iterations":int(result.nit),
                         "training_charts":len(rows),"training_families":len(counts),
                         "comparison_coordinates":"unchanged non-NOTES v54 skill values; not absolute NOTES labels"}


def predictions(base,notes):
    base=finite_array("prediction baseline",base,(len(notes),8),nonnegative=True)
    notes=finite_array("prediction raw NOTES",notes,(len(base),),nonnegative=True)
    out=base.copy();out[:,0]=np.floor(notes*100.+.5)/100.
    finite_array("prediction displayed scores",out,base.shape,nonnegative=True)
    return out


def gates(base_report,candidate_report,base_hits,hits):
    failures=[]
    if np.any(base_hits&~hits):failures.append({"gate":"no_new_historical_failures","count":int((base_hits&~hits).sum())})
    for group,base in base_report.items():
        if not base["charts"]:continue
        new=candidate_report[group]
        for field in ("winner_agreement","all_declared_primary_within80"):
            if new[field]<base[field]:failures.append({"group":group,"metric":field,"baseline":base[field],"candidate":new[field]})
        for field in ("normalized_order_regret_mean","normalized_order_regret_p90","normalized_order_regret_max"):
            if new[field]>base[field]+1.e-9:failures.append({"group":group,"metric":field,"baseline":base[field],"candidate":new[field]})
    return failures


def main(args):
    private=args.private.resolve()
    if private.is_relative_to(REPO):raise ValueError("Individual evidence and fitted coefficients must stay private")
    protocol=json.loads((HERE/"protocol.json").read_text())
    lock=json.loads((HERE/"lock.json").read_text())
    for name,expected in lock["files_sha256"].items():
        if sha((HERE/name).read_bytes())!=expected:raise ValueError("Frozen pre-fit input changed: "+name)
    data=json.loads((private/"role-regression.json").read_text())["rows"]
    feature_path=private/"clock-features.jsonl.gz"
    features=pooled(read_jsonl(feature_path))
    x=np.array([features[r["md5"]] for r in data]);base=np.array([r["baseline"] for r in data])
    ids=[r["md5"] for r in data]
    require_ids("role identities",ids,ids)
    if len(data)!=91 or len(features)!=2835:raise ValueError("Frozen 91-role/2835-clock denominator differs")
    finite_array("role features",x,(91,60),nonnegative=True)
    finite_array("role baseline",base,(91,8),nonnegative=True)
    metadata={name:json.loads((args.gauge_private/"metadata"/(name+".json")).read_text()) for name in ("insane","satellite","stella")}
    groups=group_masks(data,metadata);primary=primary_mask(data);families=np.array([r["family"] for r in data])
    base_report=evaluate(base,data,groups);_,base_hits=metrics(base,primary,families)
    save(HERE/"baseline-role-regression.json",{"scope":"historically exposed regression; not independent accuracy","groups":base_report})
    folds=require_family_folds(ids,[r["family"] for r in data],[r["fold"] for r in data]);ledger=[];rounds=[]
    catalog_raw=gzip.decompress((REPO/"v54/results/charts-v54.tsv.gz").read_bytes())
    catalog={r[0]:np.array(r[1:9],float) for line in catalog_raw.decode().splitlines() if (r:=line.split("\t"))}
    catalog_ids=sorted(catalog);all_x=np.array([features[md] for md in catalog_ids]);all_base=np.array([catalog[md] for md in catalog_ids])
    if len(catalog_ids)!=2640:raise ValueError("Frozen 2640 timed denominator differs")
    require_ids("catalogue identities",catalog_ids,catalog_ids)
    finite_array("catalogue features",all_x,(2640,60),nonnegative=True)
    finite_array("catalogue baseline",all_base,(2640,8),nonnegative=True)
    model_dir=private/"models";model_dir.mkdir(exist_ok=True)
    run_lock={"protocol_sha256":sha((HERE/"protocol.json").read_bytes()),"train_code_sha256":sha(Path(__file__).read_bytes()),
              "features_sha256":sha(feature_path.read_bytes()),"human_regression_private_sha256":sha((private/"role-regression.json").read_bytes()),
              "planned_optimizer_solves":72,"begin_utc":__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()}
    save(HERE/"training-lock.json",run_lock)
    for stage,channel_count,statistics in (("R1",3,(0,1,2)),("R2",8,(0,1,2)),("R3",12,(0,1,2)),("R4",12,(0,1,2,3,4))):
        columns=np.array([c*5+s for c in range(channel_count) for s in statistics])
        settings=[]
        for ridge in protocol["fit_design"]["ridges"]:
            oof=np.zeros(len(data));coef=None
            for held in (*range(5),-1):
                use=folds!=held if held>=0 else np.ones(len(data),bool)
                train_rows=[r for r,t in zip(data,use) if t]
                begun=time.monotonic()
                coefficient,info=fit(x[use][:,columns],train_rows,ridge)
                if held>=0:oof[~use]=x[~use][:,columns]@coefficient
                else:coef=coefficient
                record={"round":stage,"ridge":ridge,"held_family_fold":held,"features":len(columns),
                        "elapsed_seconds":time.monotonic()-begun,"status":"completed",**info}
                ledger.append(record)
                with (private/"fit-ledger.jsonl").open("a") as stream:stream.write(json.dumps(record)+"\n")
            direct_raw=x[:,columns]@coef;direct=predictions(base,direct_raw);oof_scores=predictions(base,oof)
            finite_array("OOF raw NOTES",oof,(91,),nonnegative=True)
            direct_report=evaluate(direct,data,groups);oof_report=evaluate(oof_scores,data,groups)
            _,direct_hits=metrics(direct,primary,families)
            failures=gates(base_report,direct_report,base_hits,direct_hits)
            key=f"{stage}-ridge-{ridge:g}"
            model={"schema":"v55-notes-physical-price-1","round":stage,"ridge":ridge,
                   "columns":columns.tolist(),"features":[CHANNELS[c//5]+"."+STATS[c%5] for c in columns],
                   "coefficient":coef.tolist(),"intercept":0.,"product_accepted":False}
            save(model_dir/(key+".json"),model)
            np.savez_compressed(model_dir/(key+"-predictions.npz"),ids=np.array([r["md5"] for r in data]),
                                direct_raw=direct_raw,oof_raw=oof,direct_scores=direct,oof_scores=oof_scores)
            settings.append({"key":key,"round":stage,"ridge":ridge,"features":len(columns),
                             "model_sha256":sha((model_dir/(key+".json")).read_bytes()),
                             "historical_direct":direct_report,"family_OOF_development":oof_report,
                             "historical_gate_failures":failures})
        def rank(setting):
            m=setting["family_OOF_development"]["all"]
            return (-m["winner_agreement"],m["normalized_order_regret_mean"],setting["features"],protocol["fit_design"]["ridges"].index(setting["ridge"]))
        chosen=min(settings,key=rank);model=json.loads((model_dir/(chosen["key"]+".json")).read_text())
        new_raw=all_x[:,model["columns"]]@np.array(model["coefficient"])
        new=predictions(all_base,new_raw);delta=new[:,0]-all_base[:,0]
        np.savez_compressed(model_dir/(stage+"-catalogue.npz"),ids=np.array(catalog_ids),notes_raw=new_raw,scores=new)
        result={"round":stage,"selected":chosen["key"],"selection":"family OOF development ranking; full fit historical regression separate",
                "actual_fits":18,"settings":settings,"selected_historical_gate_failures":chosen["historical_gate_failures"],
                "full_timed_catalogue":{"charts":len(catalog_ids),"notes_decreased":int((delta<0).sum()),
                    "notes_increased":int((delta>0).sum()),"notes_unchanged":int((delta==0).sum()),
                    "notes_minimum_change":float(delta.min()),"notes_maximum_change":float(delta.max()),
                    "other_seven_axes_max_change":float(np.max(np.abs(new[:,1:]-all_base[:,1:]))),
                    "interpretation":"calculation changes only, no human error label or absolute-accuracy claim"},
                "physical_gates":"evaluated separately from frozen 28-original matrix",
                "accepted":False,"new_human_evaluations":0}
        rounds.append(result);save(HERE/(stage+"-training.json"),result)
        print(json.dumps({"round":stage,"completed_fits":len(ledger),"selected":chosen["key"],
              "direct":chosen["historical_direct"]["all"],"OOF":chosen["family_OOF_development"]["all"],
              "historical_gate_failures":len(chosen["historical_gate_failures"])}),flush=True)
    save(HERE/"fit-ledger.json",{"schema":"v55-notes-fit-ledger-1","actual_fits":len(ledger),
        "OOF_fits":sum(r["held_family_fold"]>=0 for r in ledger),"whole_regression_fits":sum(r["held_family_fold"]==-1 for r in ledger),
        "rounds":4,"parameter_configurations":12,"optimizer_iterations_are_not_extra_fits":True,
        "training_lock":run_lock,"runs":ledger})
    save(HERE/"training-summary.json",{"actual_fits":len(ledger),"rounds":4,"product_changed":False,
        "selected":[r["selected"] for r in rounds],"historical_gate_failures":[len(r["selected_historical_gate_failures"]) for r in rounds],
        "new_human_evaluations":0,"independent_accuracy_claim":False,"new_absolute_NOTES_targets":0})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("gauge_private",type=Path)
    main(p.parse_args())
