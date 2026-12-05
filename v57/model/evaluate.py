"""Evaluate saved joint coefficients against every fixed v57 comparison."""
import argparse
import json
from pathlib import Path
import numpy as np
from data import load,sha
from metrics import AXES,SIX,TARGETS,PRESERVED,compare,specialist_compare,predictions,spread
from controls import evaluate_controls


def save(path,value):
    if path.exists():raise ValueError("Refusing to replace a completed evaluation")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")


def catalogue_groups(ids,metadata):
    out={"all":np.ones(len(ids),bool)};known=np.zeros(len(ids),bool)
    for table,rows in metadata.items():
        levels={r.get("md5",""):r.get("level") for r in rows}
        bounds=((1,8),(9,16),(17,25)) if table=="insane" else ((0,4),(5,8),(9,12))
        for band,(lo,hi) in zip(("low","middle","high"),bounds):
            def inside(md):
                try:level=int(levels.get(md))
                except (ValueError,TypeError):return False
                return lo<=level<=hi
            use=np.array([inside(md) for md in ids]);out[table+"_"+band]=use;known|=use
    out["source_band_unknown"]=~known
    return out


def catalogue_report(base,candidate,ids,metadata):
    out={}
    for group,use in catalogue_groups(ids,metadata).items():
        if not use.any():out[group]={"charts":0,"absolute_radar_accuracy":"unvalidated"};continue
        a,b=base[use],candidate[use]
        out[group]={"charts":int(use.sum()),"absolute_radar_accuracy":"no absolute human radar targets; change distribution only",
                    "changed_axis_values":{AXES[j]:int((a[:,j]!=b[:,j]).sum()) for j in range(8)},
                    "target_delta":{AXES[j]:spread(b[:,j]-a[:,j]) for j in TARGETS},
                    "target_absolute_delta":{AXES[j]:spread(np.abs(b[:,j]-a[:,j])) for j in TARGETS},
                    "six_axis_winner_changes":int((a[:,SIX].argmax(1)!=b[:,SIX].argmax(1)).sum()),
                    "eight_axis_winner_changes":int((a.argmax(1)!=b.argmax(1)).sum())}
    return out


def main(args):
    private=args.private.resolve();round_dir=private/"rounds"/args.round
    lock=json.loads(args.lock.read_text());locksha=sha(args.lock)
    for name,digest in lock["source_sha256"].items():
        if sha(Path(__file__).parent/name)!=digest:raise ValueError("Frozen evaluator helper changed: "+name)
    d=load(private,args.metadata)
    fit=json.loads((round_dir/"fit-full.json").read_text());beta=np.array(fit["coefficients"])
    fits=[json.loads((round_dir/("fit-"+str(f)+".json")).read_text()) for f in list(range(5))+["full"]]
    if any(x["round_lock_sha256"]!=locksha for x in fits):raise ValueError("Coefficient lock changed")
    oof=json.loads((round_dir/"oof.json").read_text())
    if oof["ids"]!=[r["md5"] for r in d["rows"]]:raise ValueError("OOF order changed")
    full,raw=predictions(d["base"],d["x"],beta)
    historic,hraw=predictions(d["historical_base"],d["historical_x"],beta)
    specs,sraw=predictions(d["specialist_base"],d["specialist_x"],beta)
    catalog,craw=predictions(d["catalogue_base"],d["catalogue_x"],beta)
    controls=json.loads((private/"controls.json").read_text())
    physical=evaluate_controls(controls,beta)
    result={"schema":"v57-joint-candidate-evaluation-1","round":args.round,"round_lock_sha256":locksha,
            "actual_joint_fits":6,"OOF_models":5,"full_models":1,"all_optimizers_converged":all(x["optimizer_success"] for x in fits),
            "full_historical91":compare(d["base"],full,d["rows"],d["groups"]),
            "family_OOF91":compare(d["base"],np.array(oof["scores"]),d["rows"],d["groups"]),
            "expanded_historical97":compare(d["historical_base"],historic,d["historical_rows"],d["historical_groups"]),
            "specialist47":specialist_compare(d["specialist_base"],specs),
            "whole2640":catalogue_report(d["catalogue_base"],catalog,d["catalogue_ids"],d["metadata"]),
            "protected_five_catalogue_exact":bool(np.array_equal(d["catalogue_base"][:,PRESERVED],catalog[:,PRESERVED])),
            "physical":physical,"coefficient_checkpoint_sha256":{str(x["fold"]):sha(round_dir/("fit-"+str(x["fold"])+".json")) for x in fits},
            "secondary_relation_not_absolute_score":True,"new_human_labels":0,"product_modified":False,
            "full_native_product_integration":"required before adoption; not claimed by archive replay"}
    result["all_research_gates_passed"]=bool(result["all_optimizers_converged"] and result["protected_five_catalogue_exact"] and
        all(result[k]["passed"] for k in ("full_historical91","family_OOF91","expanded_historical97","specialist47","physical")))
    save(round_dir/"predictions.json",{"current91_ids":[r["md5"] for r in d["rows"]],"current91_scores":full.tolist(),
        "current91_target_raw":raw.tolist(),"historical97_ids":[r["md5"] for r in d["historical_rows"]],
        "historical97_scores":historic.tolist(),"historical97_target_raw":hraw.tolist(),
        "specialist47_ids":[r["md5"] for r in d["specialist_rows"]],"specialist47_scores":specs.tolist(),
        "specialist47_target_raw":sraw.tolist(),"catalogue2640_ids":d["catalogue_ids"],
        "catalogue2640_scores":catalog.tolist(),"catalogue2640_target_raw":craw.tolist()})
    result["private_predictions_sha256"]=sha(round_dir/"predictions.json")
    save(args.output,result)
    print(json.dumps({"round":args.round,"full_winner":result["full_historical91"]["candidate"]["all"]["winner_agreement"],
        "OOF_winner":result["family_OOF91"]["candidate"]["all"]["winner_agreement"],
        "expanded_winner":result["expanded_historical97"]["candidate"]["all"]["winner_agreement"],
        "specialist":result["specialist47"]["candidate"],"physical_passed":physical["passed"],
        "all_research_gates_passed":result["all_research_gates_passed"]}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("metadata",type=Path);p.add_argument("round")
    p.add_argument("lock",type=Path);p.add_argument("output",type=Path)
    main(p.parse_args())
