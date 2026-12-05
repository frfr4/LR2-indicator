"""Execute and evaluate a frozen R3/R4 common balance candidate."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
from data import load,sha
from balance_qp import fit,prior,predict
from balance_physical import assess
from metrics import AXES,SIX,TARGETS,PRESERVED,EPS,compare,row_state,specialist_state
from evaluate import catalogue_report


def save(path,value):
    if path.exists():raise ValueError("Refusing to overwrite a balance checkpoint")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")


def core_role(base,new,rows,group):
    b=row_state(base,rows);c=row_state(new,rows);fail=[]
    for key in ("hit","named_tied","each_strong","all_strong","pair_ok"):
        lost=int(np.count_nonzero(b[key]&~c[key]))
        if lost:fail.append({"gate":"preserve_existing_"+key,"lost":lost})
    return {"passed":not fail,"core_failures":fail,"legacy_strict_diagnostic":compare(base,new,rows,group)}


def core_specialist(base,new):
    b=specialist_state(base);c=specialist_state(new)
    lost={k:int((b[k]&~c[k]).sum()) for k in ("top2","within80")}
    return {"charts":47,"baseline":{k:int(v.sum()) for k,v in b.items()},"candidate":{k:int(v.sum()) for k,v in c.items()},
            "lost_existing_positive":lost,"top1_is_diagnostic_only":True,"passed":not any(lost.values())}


def main(args):
    private=args.private.resolve();repo=args.repo.resolve();lock=json.loads(args.lock.read_text());locksha=sha(args.lock)
    for name,digest in lock["source_sha256"].items():
        if sha(Path(__file__).parent/name)!=digest:raise ValueError("Frozen balance source changed: "+name)
    for name,digest in lock["private_inputs_sha256"].items():
        if sha(private/name)!=digest:raise ValueError("Frozen balance input changed: "+name)
    if sha(repo/"v57/balance-protocol.md")!=lock["balance_protocol_sha256"]:raise ValueError("Balance acceptance scope changed")
    d=load(private,args.metadata);inputs=json.loads((private/"balance-inputs.json").read_text());dim=lock["features"]
    features=inputs["features14"]
    x=lambda rows:np.array([features[r["md5"]][:dim] for r in rows])
    training_x=x(d["rows"]);rd=private/"rounds"/args.round;rd.mkdir(parents=True,exist_ok=True)
    oof=d["base"].copy();fits=[];lp=[]
    for fold in list(range(5))+["full"]:
        use=np.array([fold=="full" or r["fold"]!=fold for r in d["rows"]]);held=~use
        train_rows=[r for r,yes in zip(d["rows"],use) if yes]
        if fold!="full" and ({r["family"] for r in train_rows}&{r["family"] for r,yes in zip(d["rows"],held) if yes}):raise ValueError("Family leakage")
        result,diagnostic=fit(train_rows,training_x[use],d["base"][use],args.round,fold,locksha)
        result["executed_source_sha256"]=lock["source_sha256"]
        save(rd/("fit-"+str(fold)+".json"),result);save(rd/("LP-"+str(fold)+".json"),diagnostic)
        fits.append(result);lp.append(diagnostic)
        with (private/"fit-ledger.jsonl").open("a") as stream:
            stream.write(json.dumps({k:result[k] for k in ("round","fold","candidate_optimizer_calls","diagnostic_LP_calls","started_utc","completed_utc",
                "elapsed_seconds","round_lock_sha256","optimizer_success","optimizer_status","max_primal_violation_points")})+"\n")
        if fold!="full":oof[held]=predict(d["base"][held],training_x[held],np.array(result["coefficients"]))[0]
        print(json.dumps({"round":args.round,"fold":fold,"LP_feasible":diagnostic["success"],"QP_success":result["optimizer_success"],
                          "primal_violation_points":result["max_primal_violation_points"]}),flush=True)
    beta=np.array(fits[-1]["coefficients"])
    current,raw=predict(d["base"],training_x,beta)
    historical,hraw=predict(d["historical_base"],x(d["historical_rows"]),beta)
    specialist,sraw=predict(d["specialist_base"],x(d["specialist_rows"]),beta)
    catalogue_x=np.array([features[md][:dim] for md in d["catalogue_ids"]]);catalogue,craw=predict(d["catalogue_base"],catalogue_x,beta)
    source91,_=predict(d["base"],training_x,prior(dim));source_catalogue,_=predict(d["catalogue_base"],catalogue_x,prior(dim))
    state=row_state(d["base"],d["rows"]);direction=[]
    for i,r in enumerate(d["rows"]):
        if state["hit"][i]:continue
        winner=SIX[int(d["base"][i,SIX].argmax())]
        if winner not in TARGETS:continue
        declared=[AXES.index(a) for a in r["primary"]]
        before=d["base"][i,winner]-max(d["base"][i,j] for j in declared)
        after=current[i,winner]-max(current[i,j] for j in declared)
        direction.append({"overstated_axis":AXES[winner],"prior_margin":float(before),"candidate_margin":float(after),
                          "improved":bool(after<before-EPS),"corrected":bool(after<0.)})
    if len(direction)!=2:raise ValueError("Frozen directional cases changed")
    physical=assess(inputs,beta)
    result={"schema":"v57-user-directed-balance-candidate-1","round":args.round,"features":dim,"round_lock_sha256":locksha,
            "candidate_joint_fits":6,"diagnostic_LP_calls":6,"all_LPs_feasible":all(r["success"] for r in lp),
            "all_QPs_solver_valid":all(r["solver_valid"] for r in fits),
            "full91":core_role(d["base"],current,d["rows"],d["groups"]),"family_OOF91":core_role(d["base"],oof,d["rows"],d["groups"]),
            "expanded97":core_role(d["historical_base"],historical,d["historical_rows"],d["historical_groups"]),
            "specialists47":core_specialist(d["specialist_base"],specialist),"directional_cases":direction,"physical":physical,
            "source_only91":core_role(d["base"],source91,d["rows"],d["groups"]),
            "whole2640_vs_v54":catalogue_report(d["catalogue_base"],catalogue,d["catalogue_ids"],d["metadata"]),
            "whole2640_coefficient_effect_after_source":catalogue_report(source_catalogue,catalogue,d["catalogue_ids"],d["metadata"]),
            "five_preserved_catalogue_axes_equal":bool(np.array_equal(catalogue[:,PRESERVED],d["catalogue_base"][:,PRESERVED])),
            "new_absolute_human_score_targets":0,"whole2640_BMS_decode_claimed":False,"native_saved_coefficient_integration_required_before_adoption":True,
            "fit_checkpoint_sha256":{str(r["fold"]):sha(rd/("fit-"+str(r["fold"])+".json")) for r in fits}}
    result["balance_core_passed"]=bool(result["all_QPs_solver_valid"] and result["five_preserved_catalogue_axes_equal"] and
        all(result[k]["passed"] for k in ("full91","family_OOF91","expanded97","specialists47","physical")) and all(r["improved"] for r in direction))
    save(rd/"predictions.json",{"current91":current.tolist(),"current91_raw":raw.tolist(),"OOF91":oof.tolist(),
        "historical97":historical.tolist(),"historical97_raw":hraw.tolist(),"specialists47":specialist.tolist(),"specialists47_raw":sraw.tolist(),
        "catalogue2640":catalogue.tolist(),"catalogue2640_raw":craw.tolist(),"catalogue_ids":d["catalogue_ids"]})
    result["private_predictions_sha256"]=sha(rd/"predictions.json")
    save(repo/"v57/model/rounds"/args.round/"results.json",result)
    print(json.dumps({"round":args.round,"full91":result["full91"]["legacy_strict_diagnostic"]["candidate"]["all"]["winner_agreement"],
        "OOF91":result["family_OOF91"]["legacy_strict_diagnostic"]["candidate"]["all"]["winner_agreement"],
        "expanded97":result["expanded97"]["legacy_strict_diagnostic"]["candidate"]["all"]["winner_agreement"],
        "specialists":result["specialists47"]["candidate"],"physical":physical["passed"],"balance_core_passed":result["balance_core_passed"]}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("metadata",type=Path);p.add_argument("repo",type=Path)
    p.add_argument("round");p.add_argument("lock",type=Path);main(p.parse_args())
