"""Reconstruct every saved fold normalization, prior matrix and prediction."""
import argparse
import datetime
import json
from pathlib import Path
import numpy as np
from data import load,sha
from train import design,PRIOR
from metrics import family_weights,predictions


def main(args):
    d=load(args.private,args.metadata);rd=args.private/"rounds"/args.round
    lock=json.loads(args.lock.read_text());locksha=sha(args.lock)
    stamp=datetime.datetime.fromisoformat(lock["frozen_utc"])
    for file,digest in lock["source_sha256"].items():
        if sha(rd/"source"/file)!=digest:raise ValueError("Saved source differs")
    reproduced=d["base"].copy();rms_error=gram_error=0.;after_lock=True;coefficients=[]
    for fold in list(range(5))+["full"]:
        fit=json.loads((rd/("fit-"+str(fold)+".json")).read_text())
        if fit["round_lock_sha256"]!=locksha:raise ValueError("Model uses another lock")
        use=np.array([fold=="full" or r["fold"]!=fold for r in d["rows"]]);train_rows=[r for r,yes in zip(d["rows"],use) if yes]
        if fit["training_ids"]!=[r["md5"] for r in train_rows]:raise ValueError("Wrong training membership")
        if fit["training_families"]!=sorted({r["family"] for r in train_rows}):raise ValueError("Wrong training families")
        w=family_weights(train_rows);x=d["x"][use];rms=np.sqrt(w@(x*x));rms=np.where(rms>1.e-12,rms,1.)
        z=design(x/rms);gram=np.einsum("n,naj,nak->jk",w,z[:,(3,4,1),:],z[:,(3,4,1),:])/3.
        rms_error=max(rms_error,float(np.max(np.abs(rms-np.array(fit["rms"])))))
        gram_error=max(gram_error,float(np.max(np.abs(gram-np.array(fit["function_prior_gram"])))))
        after_lock&=stamp<=datetime.datetime.fromisoformat(fit["started_utc"])<=datetime.datetime.fromisoformat(fit["completed_utc"])
        beta=np.array(fit["coefficients"])
        if not np.isfinite(beta).all() or (beta<0).any():raise ValueError("Invalid saved physical coefficient")
        coefficients.append(beta.tolist())
        if fold!="full":reproduced[~use]=predictions(d["base"][~use],d["x"][~use],beta)[0]
        else:full_beta=beta
    oof=np.array(json.loads((rd/"oof.json").read_text())["scores"]);oof_error=float(np.max(np.abs(reproduced-oof)))
    saved=json.loads((rd/"predictions.json").read_text());errors={}
    for key,base,x in (("current91",d["base"],d["x"]),("historical97",d["historical_base"],d["historical_x"]),
                       ("specialist47",d["specialist_base"],d["specialist_x"]),("catalogue2640",d["catalogue_base"],d["catalogue_x"])):
        score,raw=predictions(base,x,full_beta)
        errors[key]={"display_max_abs":float(np.max(np.abs(score-np.array(saved[key+"_scores"])))),
                     "raw_max_abs":float(np.max(np.abs(raw-np.array(saved[key+"_target_raw"]))))}
    report={"schema":"v57-joint-coefficient-replay-1","round":args.round,"joint_models":6,"coefficient_vectors_saved":6,
            "rms_max_abs_error":rms_error,"function_gram_max_abs_error":gram_error,"OOF_display_max_abs_error":oof_error,
            "prediction_replay":errors,"all_solve_times_after_lock":after_lock,"coefficient_minimum":min(min(b) for b in coefficients),
            "unique_saved_vectors":len({tuple(b) for b in coefficients}),"candidate_fits_during_replay":0,
            "passed":rms_error==0. and gram_error==0. and oof_error==0. and after_lock and all(v==0. for r in errors.values() for v in r.values())}
    if args.output.exists():raise ValueError("Replay already saved")
    args.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("private",type=Path);p.add_argument("metadata",type=Path)
    p.add_argument("round");p.add_argument("lock",type=Path);p.add_argument("output",type=Path);main(p.parse_args())
