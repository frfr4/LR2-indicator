"""Train-only ordinal constraints with the closest common physical function.

No guard/expanded-regression observations enter the objective or constraints.
R3 uses eight repaired-source terms; R4 appends six observed return/debt terms.
"""
from __future__ import annotations
from collections import Counter
import datetime
import time
import numpy as np
from scipy.optimize import LinearConstraint,minimize,linprog
from metrics import AXES,SIX,TARGETS,EPS,family_weights,finite

PRIOR8=np.array([.98739999999999994,.014999999999999999,.98739999999999994,.014999999999999999,
                 .97655187470600424,.010758519096271176,.015880892960641331,.0083606991009495014])
FEATURE_AXIS14=(3,3,4,4,1,1,1,1,3,3,4,4,1,1)
SCORE_UNIT=100.
ORDER_MARGIN=.01
RANK_EPS_MULTIPLIER=1.
TIEBREAK_RELATIVE_TRACE=1.e-10


def prior(dimensions):
    if dimensions not in (8,14):raise ValueError("Undeclared feature count")
    return np.r_[PRIOR8,np.zeros(dimensions-8)]


def design(x):
    out=np.zeros((len(x),8,x.shape[1]))
    for j,a in enumerate(FEATURE_AXIS14[:x.shape[1]]):out[:,a,j]=x[:,j]
    return out


def predict(base,x,beta):
    raw=np.einsum("naj,j->na",design(x),beta)
    out=np.array(base,copy=True);out[:,TARGETS]=np.floor(raw[:,TARGETS]*100.+.5)/100.
    return out,raw[:,TARGETS]


def matrices(rows,x,base):
    x=finite("balance training features",x);base=finite("balance fixed coordinates",base,(len(rows),8))
    p=prior(x.shape[1]);w=family_weights(rows)
    rms=np.sqrt(w@(x*x));rms=np.where(rms>1.e-12,rms,1.)
    z=design(x/rms[None,:]);centre=p*rms/SCORE_UNIT
    fixed=base/SCORE_UNIT;fixed[:,TARGETS]=0.
    gram=np.einsum("n,naj,nak->jk",w,z[:,TARGETS,:],z[:,TARGETS,:])/3.
    eig=np.linalg.eigvalsh(gram)
    if eig.min() < -1.e-10:raise ValueError("Physical function Gram is not PSD")
    ranktol=x.shape[1]*np.finfo(float).eps*max(1.,float(eig.max()))*RANK_EPS_MULTIPLIER
    rank=int((eig>ranktol).sum())
    tie=0. if rank==x.shape[1] else TIEBREAK_RELATIVE_TRACE*float(np.trace(gram))/x.shape[1]
    g=gram+tie*np.eye(x.shape[1])
    aa=[];bb=[];records=[];constant=[]
    def relation(i,a,b,ratio,margin,kind):
        vector=z[i,a]-ratio*z[i,b]
        bound=ratio*fixed[i,b]-fixed[i,a]+margin/SCORE_UNIT
        item={"training_row":i,"kind":kind,"higher":AXES[a],"lower":AXES[b],"ratio":ratio,"margin_points":margin}
        if not np.any(vector):
            constant.append(dict(item,satisfied=bool(bound<=EPS/SCORE_UNIT),unmodifiable_gap_points=float(-bound*SCORE_UNIT)))
        else:aa.append(vector);bb.append(bound);records.append(item)
    pivots=[]
    for i,row in enumerate(rows):
        declared=[j for j in SIX if AXES[j] in row["primary"]]
        # Selection is confined to the TRAIN row's human-declared set and
        # fixed v54 coordinates. No candidate/held-out score is consulted.
        pivot=max(declared,key=lambda j:base[i,j]);pivots.append(AXES[pivot])
        for j in SIX:
            if j not in declared:relation(i,pivot,j,1.,ORDER_MARGIN,"declared_primary_above_other")
        if len(declared)>1:
            high=max(base[i,j] for j in SIX)
            for a in declared:
                if base[i,a]>=.8*high-EPS:
                    for b in SIX:
                        if a!=b:relation(i,a,b,.8,0.,"preserve_passing_compound_primary80")
        for a in row["primary"]:
            for b in row.get("secondary",[]):
                if a!=b:relation(i,AXES.index(a),AXES.index(b),1.,ORDER_MARGIN,"explicit_primary_above_secondary")
    a=np.array(aa).reshape((-1,x.shape[1]));b=np.array(bb)
    return dict(rms=rms,z=z,centre=centre,gram=gram,g=g,gram_eigenvalues=eig,
                numerical_rank=rank,rank_tolerance=ranktol,tiebreak=tie,A=a,b=b,
                constraint_records=records,constant_relations=constant,pivots=pivots)


def utc():return datetime.datetime.now(datetime.UTC).isoformat()


def fit(rows,x,base,round_id,fold,locksha):
    m=matrices(rows,x,base);a,b=m["A"],m["b"];n=x.shape[1]
    lp_started=utc();lp_clock=time.perf_counter()
    lp=linprog(np.zeros(n),A_ub=-a,b_ub=-b,bounds=[(0.,None)]*n,method="highs")
    lp_ended=utc()
    diagnostic={"round":round_id,"fold":fold,"kind":"train-only ordinal feasibility LP", "diagnostic_optimizer_calls":1,
                "started_utc":lp_started,"completed_utc":lp_ended,"elapsed_seconds":time.perf_counter()-lp_clock,
                "round_lock_sha256":locksha,"success":bool(lp.success),"status":int(lp.status),"message":str(lp.message),
                "constraints":len(a),"variables":n,"warmstart_supplied_to_QP":False}
    if lp.success:
        diagnostic["max_primal_violation_points"]=float(max(0.,np.max(b-a@lp.x))*SCORE_UNIT)
    def objective(theta):
        delta=theta-m["centre"]
        return .5*float(delta@m["g"]@delta),m["g"]@delta
    started=utc();clock=time.perf_counter()
    result=minimize(objective,m["centre"],jac=True,method="SLSQP",bounds=[(0.,None)]*n,
        constraints=[LinearConstraint(a,b,np.inf)],options={"ftol":1.e-12,"maxiter":4000})
    ended=utc();beta=result.x*SCORE_UNIT/m["rms"]
    violation=float(max(0.,np.max(b-a@result.x))*SCORE_UNIT)
    fitted={"round":round_id,"fold":fold,"model":"closest-common-physical-function-under-training-ordinal-relations",
            "features":n,"candidate_optimizer_calls":1,"diagnostic_LP_calls":1,"started_utc":started,"completed_utc":ended,
            "elapsed_seconds":time.perf_counter()-clock,"round_lock_sha256":locksha,
            "training_ids":[r["md5"] for r in rows],"training_families":sorted({r["family"] for r in rows}),
            "training_charts":len(rows),"training_family_count":len({r["family"] for r in rows}),
            "training_primary_counts":dict(Counter(a for r in rows for a in r["primary"])),
            "rms":m["rms"].tolist(),"prior":prior(n).tolist(),"coefficients":beta.tolist(),
            "function_prior_gram":m["gram"].tolist(),"function_prior_gram_eigenvalues":m["gram_eigenvalues"].tolist(),
            "numerical_rank":m["numerical_rank"],"rank_tolerance":m["rank_tolerance"],"parameter_tiebreak":m["tiebreak"],
            "training_pivots":m["pivots"],"constraint_matrix":a.tolist(),"constraint_bound":b.tolist(),
            "constraint_records":m["constraint_records"],"constant_relations":m["constant_relations"],
            "constraint_types":dict(Counter(r["kind"] for r in m["constraint_records"])),
            "constant_failed_relations":sum(not r["satisfied"] for r in m["constant_relations"]),
            "optimizer_success":bool(result.success),"optimizer_status":int(result.status),"optimizer_message":str(result.message),
            "iterations":int(result.nit),"function_evaluations":int(result.nfev),"objective":float(result.fun),
            "max_primal_violation_points":violation,"nonnegative_minimum":float(beta.min()),
            "finite":bool(np.isfinite(beta).all()),"solver_valid":bool(result.success and violation<=EPS and beta.min()>=0. and np.isfinite(beta).all()),
            "score_unit":SCORE_UNIT,"ordering_margin_points":ORDER_MARGIN,"extra_human_numeric_targets":0,
            "function_prior_centre":"same corrected physical source at deployed native coefficients; added event priors zero"}
    if getattr(result,"multipliers",None) is not None:fitted["optimizer_multipliers"]=np.asarray(result.multipliers).tolist()
    return fitted,diagnostic
