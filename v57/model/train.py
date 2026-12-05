"""Actual joint nonnegative fits of the deployed JACK/CHORD/TECH terms.

Execute a frozen source copy. This file contains the R1/R2 estimators only;
later structural hypotheses use new immutable source snapshots.
"""
from __future__ import annotations
import argparse
from collections import Counter
import datetime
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
from scipy.special import logsumexp,expit
from metrics import AXES,SIX,TARGETS,family_weights,finite,primary_mask,predictions

PRIOR=np.array([.98739999999999994,.014999999999999999,.98739999999999994,.014999999999999999,
                .97655187470600424,.010758519096271176,.015880892960641331,.0083606991009495014])
FEATURE_AXIS=np.array([3,3,4,4,1,1,1,1])


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError("Refusing to overwrite a model checkpoint")
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True,allow_nan=False)+"\n")


def utc():return datetime.datetime.now(datetime.UTC).isoformat()


def design(x):
    z=np.zeros((len(x),8,8))
    for j,a in enumerate(FEATURE_AXIS):z[:,a,j]=x[:,j]
    return z


def train_one(rows,x,base,round_id,fold,locksha,source_sha):
    n=len(rows);x=finite("training native terms",x,(n,8));base=finite("training baseline",base,(n,8))
    w=family_weights(rows)
    rms=np.sqrt(w@(x*x));rms=np.where(rms>1.e-12,rms,1.)
    z=design(x/rms[None,:]);centre=PRIOR*rms/100.
    origin=np.einsum("naj,j->na",z,centre)
    fixed=base/100.;fixed[:,TARGETS]=0.
    mask=primary_mask(rows)
    pair_i=[];pair_a=[];pair_b=[];pair_w=[]
    if round_id=="R2":
        active=[r for r in rows if r.get("secondary")]
        pair_family_count=Counter(r["family"] for r in active)
        active_families=len(pair_family_count)
        for i,r in enumerate(rows):
            pairs=[(AXES.index(a),AXES.index(b)) for a in r["primary"] for b in r.get("secondary",[]) if a!=b]
            for a,b in pairs:
                pair_i.append(i);pair_a.append(a);pair_b.append(b)
                pair_w.append(1./(active_families*pair_family_count[r["family"]]*len(pairs)))
    pair_i=np.array(pair_i,int);pair_a=np.array(pair_a,int);pair_b=np.array(pair_b,int);pair_w=np.array(pair_w)

    def fun(theta):
        physical=np.einsum("naj,j->na",z,theta)
        score=fixed+physical;s=score[:,SIX]
        log_all=logsumexp(s,axis=1);log_primary=logsumexp(np.where(mask,s,-np.inf),axis=1)
        primary=float(w@(log_all-log_primary))
        grad_s=np.exp(s-log_all[:,None])-np.exp(np.where(mask,s-log_primary[:,None],-np.inf))
        dscore=np.zeros_like(score);dscore[:,SIX]=w[:,None]*grad_s
        secondary=0.
        if len(pair_i):
            gap=score[pair_i,pair_b]-score[pair_i,pair_a]
            secondary=float(pair_w@np.logaddexp(0.,gap))
            pg=pair_w*expit(gap)
            np.add.at(dscore,(pair_i,pair_b),pg);np.add.at(dscore,(pair_i,pair_a),-pg)
        delta=physical-origin
        function_change=float(w@np.sum(delta[:,TARGETS]**2,axis=1)/3.)
        dscore[:,TARGETS]+=w[:,None]*delta[:,TARGETS]/3.
        grad=np.einsum("na,naj->j",dscore,z)
        return primary+secondary+.5*function_change,grad

    started=utc();clock=time.perf_counter()
    initial_loss,initial_gradient=fun(centre)
    fit=minimize(fun,centre,jac=True,method="L-BFGS-B",bounds=[(0.,None)]*8,
                 options={"ftol":1.e-12,"gtol":1.e-8,"maxiter":4000,"maxls":50})
    ended=utc();elapsed=time.perf_counter()-clock
    beta=fit.x*100./rms
    _,gradient=fun(fit.x)
    projected=np.where((fit.x<=1.e-10)&(gradient>0.),0.,gradient)
    gram=np.einsum("n,naj,nak->jk",w,z[:,TARGETS,:],z[:,TARGETS,:])/3.
    out={"round":round_id,"fold":fold,"model":"joint-eight-native-physical-coefficients",
         "candidate_optimizer_calls":1,"started_utc":started,"completed_utc":ended,"elapsed_seconds":elapsed,
         "round_lock_sha256":locksha,"executed_source_sha256":source_sha,
         "training_ids":[r["md5"] for r in rows],"training_families":sorted({r["family"] for r in rows}),
         "training_charts":n,"training_family_count":len({r["family"] for r in rows}),
         "training_primary_counts":dict(Counter(a for r in rows for a in r["primary"])),
         "explicit_secondary_pairs_in_loss":len(pair_i),"rms":rms.tolist(),"prior":PRIOR.tolist(),
         "coefficients":beta.tolist(),"function_prior_gram":gram.tolist(),
         "function_prior_gram_eigenvalues":np.linalg.eigvalsh(gram).tolist(),
         "score_unit":100.,"prior_coefficient_in_objective":.5,"prior_uses_only_training_rows":True,
         "initial_loss":initial_loss,"final_loss":float(fit.fun),"initial_gradient":initial_gradient.tolist(),
         "projected_gradient_inf":float(np.max(np.abs(projected))),
         "iterations":int(fit.nit),"function_evaluations":int(fit.nfev),
         "optimizer_success":bool(fit.success),"optimizer_status":int(fit.status),"optimizer_message":str(fit.message),
         "nonnegative_minimum":float(beta.min()),"finite":bool(np.isfinite(beta).all())}
    return out


def main(args):
    private=args.private.resolve();round_dir=private/"rounds"/args.round
    round_dir.mkdir(parents=True,exist_ok=True)
    lock=json.loads(args.lock.read_text());locksha=sha(args.lock)
    if args.round!=lock["round"] or sha(Path(__file__))!=lock["source_sha256"]["train.py"]:
        raise ValueError("Frozen round source differs")
    for name,expected in lock["private_inputs_sha256"].items():
        if sha(private/name)!=expected:raise ValueError("Frozen round input changed: "+name)
    for name,expected in lock["source_sha256"].items():
        if sha(Path(__file__).parent/name)!=expected:raise ValueError("Frozen executed helper changed: "+name)
    inputs=json.loads((private/"inputs.json").read_text());rows=inputs["roles91"]
    features={r["id"]:r for line in gzip.open(private/"basis.jsonl.gz","rt") if (r:=json.loads(line))}
    x=np.array([features[r["md5"]]["features"] for r in rows]);base=np.array([r["baseline"] for r in rows])
    source_sha={name:sha(Path(__file__).parent/name) for name in lock["source_sha256"]}
    oof=base.copy();results=[]
    for fold in list(range(5))+["full"]:
        use=np.array([fold=="full" or r["fold"]!=fold for r in rows]);held=~use
        train_rows=[r for r,yes in zip(rows,use) if yes]
        if fold!="full" and ({r["family"] for r in train_rows}&{r["family"] for r,yes in zip(rows,held) if yes}):
            raise ValueError("Family leakage")
        fit=train_one(train_rows,x[use],base[use],args.round,fold,locksha,source_sha)
        save(round_dir/("fit-"+str(fold)+".json"),fit);results.append(fit)
        with (private/"fit-ledger.jsonl").open("a") as f:
            f.write(json.dumps({k:fit[k] for k in ("round","fold","candidate_optimizer_calls","started_utc","completed_utc",
                                                   "elapsed_seconds","round_lock_sha256","optimizer_success","optimizer_status")})+"\n")
        if fold!="full":oof[held]=predictions(base[held],x[held],fit["coefficients"])[0]
        print(json.dumps({"round":args.round,"fold":fold,"success":fit["optimizer_success"],"iterations":fit["iterations"]}),flush=True)
    save(round_dir/"oof.json",{"ids":[r["md5"] for r in rows],"scores":oof.tolist(),"round_lock_sha256":locksha})
    print(json.dumps({"round":args.round,"actual_joint_fits":len(results),"all_converged":all(r["optimizer_success"] for r in results)}),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path);p.add_argument("round",choices=("R1","R2"));p.add_argument("lock",type=Path)
    main(p.parse_args())
