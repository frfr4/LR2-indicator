"""Replay all private saved fold models; verify provenance and fixed prices."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):os.environ[key]="1"
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
sys.path.insert(0,str(HERE))
import run
import adaptive_features
from evaluation import masks,measure,gate

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def delta(a,b):
    if a.shape!=b.shape:raise ValueError("Replay shape changed")
    return float(np.abs(a-b).max()) if a.size else 0.

def main(args):
    protocol=json.loads((HERE / "protocol.json").read_text())
    for path,expected in protocol["source_sha256"].items():assert sha(REPO/path)==expected
    adaptive=json.loads((HERE/"adaptive-protocol.json").read_text())
    assert sha(REPO/adaptive["feature_source"])==adaptive["feature_source_sha256"]
    d=run.load_development(args.dataset/"development.npz")
    names=[*protocol["models"],adaptive["model"]]
    checks=[];raw_max=0.;assembled_max=0.;center_max=0.;mean_max=0.;prices=0;models=0;baseline={}
    for split in (0,1):
        r=json.loads((HERE/"results"/f"S_split{split}.json").read_text())
        with np.load(args.private/"fits"/r["digest"]/"oof.npz",allow_pickle=False) as a:
            baseline[split]={k:a[k] for k in a.files}
    for name in names:
        for split in (0,1):
            report=json.loads((HERE/"results"/f"{name}_split{split}.json").read_text())
            group=run.legacy.folds(d,split);root=args.private/"fits"/report["digest"]
            b_report=json.loads((HERE/"results"/f"S_split{split}.json").read_text())
            replay=np.full((len(d["md"]),2),np.nan);neutral=np.full_like(replay,np.nan)
            for fold in range(5):
                train,test=group!=fold,group==fold
                assert not set(d["family"][train])&set(d["family"][test])
                aux_path,aux=run.legacy.auxiliary(args.dataset,split,fold,d,group)
                path=root/f"fold_{fold}.npz"
                with np.load(path,allow_pickle=False) as a:
                    assert np.array_equal(a["mask"],test) and str(a["auxiliary_sha256"])==sha(aux_path)
                    actual=[];zero=[]
                    for j,lamp in enumerate(("easy","hard")):
                        z,w=adaptive_features.design(d,j,train) if name==adaptive["model"] else run.features.design(d,j,name)
                        assert hashlib.sha256(np.ascontiguousarray(z).tobytes()).hexdigest()==str(a[f"design_{j}_sha256"])
                        model=run.model_from(a,f"S_{j}_")
                        use=train&np.isfinite(d["Y"][:,j]);extra=train&~np.isfinite(d["Y"][:,j])&np.isfinite(aux[lamp][:,0])&(run.MODEL.aux>0)
                        joint=use|extra
                        mean_max=max(mean_max,delta(model[0],z[use].mean(0)))
                        scale=w/np.where(z[use].std(0)>1e-8,z[use].std(0),1.)
                        assert np.array_equal(model[1],scale)
                        center_max=max(center_max,delta(model[2],(z[joint]-model[0])*model[1]))
                        out=run.infer(z[test],d["F"][j,test],model,run.MODEL)
                        neu=run.infer(z[test],np.zeros_like(d["F"][j,test]),model,run.MODEL)
                        raw_max=max(raw_max,delta(out,a[f"raw_{lamp}"]),delta(neu,a[f"neutral_raw_{lamp}"]))
                        actual.append(out);zero.append(neu);models+=1
                        if name!="S":
                            original=args.private/"fits"/b_report["digest"]/f"fold_{fold}.npz"
                            with np.load(original,allow_pickle=False) as b:
                                assert np.array_equal(model[4],b[f"S_{j}_cost"])
                            assert str(a["fixed_price_source_sha256"])==sha(original);prices+=1
                    rp,rn=a["R_prediction"],a["R_neutral"]
                    if name=="S":
                        actual_r=[];zero_r=[];spec=run.Spec("none")
                        for j,lamp in enumerate(("easy","hard")):
                            z,w=run.old_design(d,j,spec);model=run.model_from(a,f"R_{j}_")
                            use=train&np.isfinite(d["Y"][:,j])
                            mean_max=max(mean_max,delta(model[0],z[use].mean(0)))
                            center_max=max(center_max,delta(model[2],(z[use]-model[0])*model[1]))
                            actual_r.append(run.infer(z[test],d["F"][j,test],model,spec))
                            zero_r.append(run.infer(z[test],np.zeros_like(d["F"][j,test]),model,spec));models+=1
                        rp2=run.predict(actual_r,d["m"],.65,.5,.5);rn2=run.predict(zero_r,d["m"],.65,.5,.5)
                        assembled_max=max(assembled_max,delta(rp,rp2),delta(rn,rn2))
                    p=.8*run.predict(actual,d["m"],*run.BLEND)+.2*rp
                    p[d["L"][test,34]<50,0]=-1.
                    n=.8*run.predict(zero,d["m"],*run.BLEND)+.2*rn
                    assembled_max=max(assembled_max,delta(p,a["pred"]),delta(n,a["neutral"]))
                    replay[test],neutral[test]=p,n
            with np.load(root/"oof.npz",allow_pickle=False) as a:
                assert np.array_equal(a["md"],d["md"]) and np.array_equal(a["fold"],group)
                assembled_max=max(assembled_max,delta(replay,a["pred"]),delta(neutral,a["neutral"]))
            fixed=masks(d["Y"],baseline[split]["pred"])
            metrics=measure(replay,d["md"],d["Y"],d["md"],d["family"],fixed)
            assert metrics==report["metrics"]
            bmetrics=measure(baseline[split]["pred"],d["md"],d["Y"],d["md"],d["family"],fixed)
            assert gate(metrics,bmetrics)==report["development_gate"]
            indices=[np.flatnonzero(d["md"]==md).item() for md in run.CONTROLS]
            change=neutral[indices]-baseline[split]["neutral"][indices]
            assert int((change>1e-9).sum())==report["causal_controls"]["raises"]
            assert float(np.maximum(change,0).max())==report["causal_controls"]["maximum_positive_change"]
            checks.append(dict(model=name,split=split,model_replay=True,metrics_exact=True,causal_guard_exact=True))
    assert raw_max==assembled_max==center_max==mean_max==0.
    result=dict(schema="v56-all-saved-fold-replay-1",source_sha256=sha(Path(__file__)),
        lamp_models_replayed=models,frozen_price_matrices_exact=prices,
        fold_model_centers_match_training_rows=True,train_anchor_mean_exact=True,family_leakage=0,
        raw_prediction_maximum_difference=raw_max,assembled_prediction_maximum_difference=assembled_max,
        center_maximum_difference=center_max,mean_maximum_difference=mean_max,model_split_runs=checks,
        new_fits=0,outside808_opened=False,Windows_builds=0,product_integrations=0,
        scope="Researcher replay of private models/data. Independent public auditor verifies the resulting aggregate and artifact fingerprints; not a new human accuracy evaluation.")
    run.dump(HERE/"verification.json",result)
    print(json.dumps({k:result[k] for k in ("lamp_models_replayed","frozen_price_matrices_exact","raw_prediction_maximum_difference","assembled_prediction_maximum_difference","new_fits")}))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("dataset",type=Path);p.add_argument("private",type=Path);main(p.parse_args())
