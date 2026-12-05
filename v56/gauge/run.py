"""Run locked neutral-motion folds; retain every model, prediction and fit event."""
import argparse
from dataclasses import asdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import time

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "v53/gaugefit"))
import train as legacy
sys.path.insert(0, str(REPO / "v54/gauge"))
from train_corrected import load_development
from search import Spec, design as old_design, learn as old_learn, infer, predict, kernel, latent
from fit_s import MODEL, BLEND
sys.path.insert(0, str(HERE))
import features
import fixed_price
from evaluation import measure, masks, gate

KEYS = ("mean", "scale", "center", "alpha", "cost")
CONTROLS = ("adc8062565ea3b203d5953d86c637d1d", "90709c02ee7092b30907df62ed3bed40")

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path, value): legacy.dump(path,value)
def save(path, **arrays): legacy.save_npz(path, **arrays)
def model_from(a, prefix): return tuple(a[prefix + key] for key in KEYS)
def add_model(a, prefix, model): a.update({prefix + key: value for key,value in zip(KEYS,model)})


def main(args):
    started=time.monotonic(); protocol=json.loads((HERE / "protocol.json").read_text())
    adaptive=None; adaptive_protocol=None
    if args.adaptive:
        adaptive_protocol=json.loads(args.adaptive.read_text())
        if adaptive_protocol["model"] != args.model: raise ValueError("Adaptive model name mismatch")
        path=REPO / adaptive_protocol["feature_source"]
        if sha(path) != adaptive_protocol["feature_source_sha256"]: raise ValueError("Adaptive source changed")
        spec=importlib.util.spec_from_file_location("v56_adaptive",path)
        adaptive=importlib.util.module_from_spec(spec); spec.loader.exec_module(adaptive)
    elif args.model not in protocol["models"]:
        raise ValueError("Candidate was not locked")
    for name,expected in protocol["source_sha256"].items():
        if sha(REPO / name) != expected: raise ValueError("Locked source changed: " + name)
    if sha(args.dataset / "development.npz") != protocol["development_sha256"]: raise ValueError("Dataset changed")
    args.private=args.private.resolve()
    if args.private.is_relative_to(REPO): raise ValueError("Checkpoints must stay private")
    d=load_development(args.dataset / "development.npz"); group=legacy.folds(d,args.split)
    zero_extension_equal=all(np.array_equal(a,b) for j in (0,1)
        for a,b in zip(features.design(d,j,"S"),features.design(d,j,"FP_CONTROL")))
    if not zero_extension_equal: raise ValueError("Zero-extension control design changed")
    signature=dict(model=args.model,split=args.split,protocol_sha256=sha(HERE / "protocol.json"),
        adaptive_protocol_sha256=sha(args.adaptive) if args.adaptive else None,
        hyperparameters=asdict(MODEL),blend=list(BLEND),source_commit=protocol["prefit_commit"],
        dataset_sha256=protocol["development_sha256"],fold_sha256=hashlib.sha256(group.tobytes()).hexdigest())
    digest=hashlib.sha256(json.dumps(signature,sort_keys=True).encode()).hexdigest()
    root=args.private / "fits" / digest; root.mkdir(parents=True,exist_ok=True)
    dump(root / "specification.json",signature)
    pred=np.full((len(d["md"]),2),np.nan); neutral=np.full_like(pred,np.nan)
    events_path=root / "fit-events.json"
    events=json.loads(events_path.read_text()) if events_path.exists() else []
    new_fits=0
    def event(role,fold,gauge):
        nonlocal new_fits
        events.append(dict(finished_ns=time.time_ns(),model=args.model,split=args.split,fold=fold,
                           gauge=gauge,role=role,lamp_fits=1))
        dump(events_path,events); new_fits+=1
    report_dir=HERE / "results"; report_dir.mkdir(exist_ok=True)
    baseline_report=None
    if args.model != "S": baseline_report=json.loads((report_dir / f"S_split{args.split}.json").read_text())
    fold_reports=[]
    for fold in range(5):
        cache=root / f"fold_{fold}.npz"
        aux_path,aux=legacy.auxiliary(args.dataset,args.split,fold,d,group)
        training,test=group != fold, group == fold
        if set(d["family"][training]) & set(d["family"][test]): raise ValueError("Family leakage")
        y=d["Y"].copy();y[~training]=np.nan
        if not cache.exists():
            arrays={"mask":test,"auxiliary_sha256":np.array(sha(aux_path))}
            if args.model == "S":
                prior=[];prior_neutral=[]
                for j,lamp in enumerate(("easy","hard")):
                    rs=Spec("none");rz,rw=old_design(d,j,rs)
                    rm=old_learn(rz,rw,d["F"][j],j,rs,d["pop"],y[:,j],training,d["m"],aux[lamp],y[:,1] if j==0 else None)
                    event("R_reproduction",fold,lamp);add_model(arrays,f"R_{j}_",rm)
                    prior.append(infer(rz[test],d["F"][j,test],rm,rs))
                    prior_neutral.append(infer(rz[test],np.zeros_like(d["F"][j,test]),rm,rs))
                rp=predict(prior,d["m"],.65,.5,.5);rn=predict(prior_neutral,d["m"],.65,.5,.5)
            else:
                baseline=args.private / "fits" / baseline_report["digest"] / f"fold_{fold}.npz"
                with np.load(baseline,allow_pickle=False) as b:
                    assert np.array_equal(b["mask"],test) and str(b["auxiliary_sha256"])==sha(aux_path)
                    rp,rn=b["R_prediction"],b["R_neutral"]
                    prices=[b[f"S_{j}_cost"].copy() for j in (0,1)]
                arrays["fixed_price_source_sha256"]=np.array(sha(baseline))
            outputs=[]; neutral_outputs=[]
            for j,lamp in enumerate(("easy","hard")):
                z,w=(adaptive.design(d,j,training) if adaptive else features.design(d,j,args.model))
                if not np.isfinite(z).all() or not np.isfinite(w).all(): raise ValueError("Non-finite feature")
                if args.model == "S":
                    model=old_learn(z,w,d["F"][j],j,MODEL,d["pop"],y[:,j],training,d["m"],aux[lamp],y[:,1] if j==0 else None)
                else:
                    model=fixed_price.learn(kernel,latent,z,w,d["F"][j],j,MODEL,d["pop"],y[:,j],training,d["m"],aux[lamp],prices[j],y[:,1] if j==0 else None)
                    assert np.array_equal(model[4],prices[j])
                role="S_reproduction" if args.model=="S" else "fixed_price_control" if args.model=="FP_CONTROL" else "neutral_motion_candidate"
                event(role,fold,lamp);add_model(arrays,f"S_{j}_",model)
                arrays[f"design_{j}_sha256"]=np.array(hashlib.sha256(np.ascontiguousarray(z).tobytes()).hexdigest())
                out=infer(z[test],d["F"][j,test],model,MODEL)
                neu=infer(z[test],np.zeros_like(d["F"][j,test]),model,MODEL)
                outputs.append(out);neutral_outputs.append(neu)
                arrays[f"raw_{lamp}"]=out;arrays[f"neutral_raw_{lamp}"]=neu
            p=.8*predict(outputs,d["m"],*BLEND)+.2*rp
            n=.8*predict(neutral_outputs,d["m"],*BLEND)+.2*rn
            p[d["L"][test,34]<50,0]=-1.
            if not np.isfinite(p).all() or not np.isfinite(n).all(): raise ValueError("Non-finite model prediction")
            arrays.update(pred=p,neutral=n,R_prediction=rp,R_neutral=rn)
            save(cache,**arrays)
            print(json.dumps(dict(model=args.model,split=args.split,fold=fold,completed=True,elapsed_s=round(time.monotonic()-started,2))),flush=True)
        with np.load(cache,allow_pickle=False) as a:
            assert np.array_equal(a["mask"],test) and str(a["auxiliary_sha256"])==sha(aux_path)
            pred[test],neutral[test]=a["pred"],a["neutral"]
        fold_reports.append(dict(fold=fold,train_charts=int(training.sum()),test_charts=int(test.sum()),
            train_families=len(set(d["family"][training])),test_families=len(set(d["family"][test])),
            reference_targets=np.isfinite(d["Y"][training]).sum(axis=0).tolist(),
            checkpoint_sha256=sha(cache),auxiliary_sha256=sha(aux_path)))
    save(root / "oof.npz",md=d["md"],pred=pred,neutral=neutral,fold=group)
    if args.model=="S":
        old_report=json.loads((REPO / f"v54/gauge/corrected-results/S_split{args.split}.json").read_text())
        with np.load(args.dataset.parent / "fits-corrected" / old_report["digest"] / "oof.npz",allow_pickle=False) as b:
            assert np.array_equal(b["md"],d["md"])
            delta=float(np.abs(pred-b["pred"]).max())
            if delta>1e-9: raise ValueError(f"Original S reproduction drift: {delta}")
        baseline_prediction=pred; baseline_neutral=neutral
    else:
        with np.load(args.private / "fits" / baseline_report["digest"] / "oof.npz",allow_pickle=False) as b:
            assert np.array_equal(b["md"],d["md"])
            baseline_prediction=b["pred"]; baseline_neutral=b["neutral"]
        delta=None
    frozen=masks(d["Y"],baseline_prediction)
    metrics=measure(pred,d["md"],d["Y"],d["md"],d["family"],frozen)
    reference=measure(baseline_prediction,d["md"],d["Y"],d["md"],d["family"],frozen)
    decision=gate(metrics,reference)
    idx=[np.flatnonzero(d["md"]==md).item() for md in CONTROLS]
    changes=neutral[idx]-baseline_neutral[idx]
    controls=dict(kind="heldout OOF-neutral; not deployed product validation",comparisons=4,
                  raises=int((changes>1e-9).sum()),maximum_positive_change=float(np.maximum(changes,0).max()),
                  passed=bool((changes<=1e-9).all()))
    result=dict(**signature,digest=digest,metrics=metrics,development_gate=decision,
        causal_controls=controls,adoption_gate_passed=decision["passed"] and controls["passed"],
        folds=fold_reports,original_S_maximum_reproduction_difference=delta,
        newly_executed_lamp_fits=new_fits,cumulative_executed_lamp_fits=len(events),
        prediction_sha256=sha(root / "oof.npz"),fit_events_sha256=sha(events_path),
        elapsed_seconds=time.monotonic()-started,outside808_opened=False,product_installed=False,
        zero_extension_design_equals_FP_CONTROL=zero_extension_equal,
        frozen_price_policy="Exact original S fold matrix, including paired recovery price. R prior and legacy blend unchanged.")
    if args.model not in ("S","FP_CONTROL"):
        control=json.loads((report_dir / f"FP_CONTROL_split{args.split}.json").read_text())
        result["fixed_price_control_gate"]=gate(metrics,control["metrics"])
    dump(root / "result.json",result);dump(report_dir / f"{args.model}_split{args.split}.json",result)
    print(json.dumps(dict(model=args.model,split=args.split,actual_fits=new_fits,gate=decision["passed"],
        failed_conditions=len(decision["failures"]),causal_controls=controls,
        mae={g:metrics[g]["all"]["mae"] for g in ("easy","hard","gap")})),flush=True)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("dataset",type=Path);p.add_argument("private",type=Path)
    p.add_argument("--model",required=True);p.add_argument("--split",type=int,choices=(0,1),required=True)
    p.add_argument("--adaptive",type=Path)
    main(p.parse_args())
