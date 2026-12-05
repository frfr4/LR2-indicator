"""R5: preserve passed relations, learn downward common prices from errors."""
from collections import Counter,defaultdict
import time
import numpy as np
from scipy.optimize import LinearConstraint,minimize,linprog
from balance_qp import matrices,prior,utc,SCORE_UNIT
from metrics import AXES,EPS

PRIOR_MULTIPLIER=1.


def prepare(rows,x,base):
    m=matrices(rows,x,base);hard=[];soft=[];seen=set()
    for j,r in enumerate(m["constraint_records"]):
        i=r["training_row"];a=AXES.index(r["higher"]);b=AXES.index(r["lower"])
        old_gap=base[i,a]-r["ratio"]*base[i,b]
        if old_gap>=r["margin_points"]-EPS:
            hard.append(j)
        else:
            signature=(i,a,b,r["ratio"],r["margin_points"])
            if signature not in seen:soft.append(j);seen.add(signature)
    per_chart=Counter(m["constraint_records"][j]["training_row"] for j in soft)
    active_rows=sorted(per_chart)
    family_counts=Counter(rows[i]["family"] for i in active_rows)
    active_families=len(family_counts)
    weights=np.array([1./(active_families*family_counts[rows[m["constraint_records"][j]["training_row"]]["family"]]
                           *per_chart[m["constraint_records"][j]["training_row"]]) for j in soft])
    m.update(hard_indices=hard,soft_indices=soft,soft_weights=weights,
             active_chart_count=len(active_rows),active_family_count=active_families)
    return m


def fit(rows,x,base,round_id,fold,locksha):
    if x.shape[1]!=8:raise ValueError("R5 is the preregistered eight-term downward-price model")
    m=prepare(rows,x,base);hard=m["hard_indices"];soft=m["soft_indices"]
    a=m["A"][hard];b=m["b"][hard];sa=m["A"][soft];sb=m["b"][soft];w=m["soft_weights"]
    upper=m["centre"].copy();bounds=[(0.,float(value)) for value in upper]
    lp_start=utc();clock=time.perf_counter()
    lp=linprog(np.zeros(8),A_ub=-a,b_ub=-b,bounds=bounds,method="highs")
    diagnostic={"round":round_id,"fold":fold,"kind":"train-only preservation feasibility with global coefficient upper bounds",
        "diagnostic_optimizer_calls":1,"started_utc":lp_start,"completed_utc":utc(),"elapsed_seconds":time.perf_counter()-clock,
        "round_lock_sha256":locksha,"success":bool(lp.success),"status":int(lp.status),"message":str(lp.message),
        "constraints":len(a),"variables":8,"warmstart_supplied_to_QP":False}
    def objective(theta):
        delta=theta-m["centre"]
        error=np.maximum(0.,sb-sa@theta)
        value=.5*float(w@(error*error)+PRIOR_MULTIPLIER*(delta@m["g"]@delta))
        gradient=PRIOR_MULTIPLIER*m["g"]@delta-sa.T@(w*error)
        return value,gradient
    start=utc();clock=time.perf_counter()
    result=minimize(objective,m["centre"],jac=True,method="SLSQP",bounds=bounds,
        constraints=[LinearConstraint(a,b,np.inf)],options={"ftol":1.e-12,"maxiter":4000})
    beta=result.x*SCORE_UNIT/m["rms"]
    violation=float(max(0.,np.max(b-a@result.x))*SCORE_UNIT)
    above=float(max(0.,np.max(beta-prior(8))))
    fitted={"round":round_id,"fold":fold,"model":"nonincreasing-native-prices-with-failed-order-squared-hinges",
        "features":8,"candidate_optimizer_calls":1,"diagnostic_LP_calls":1,"started_utc":start,"completed_utc":utc(),
        "elapsed_seconds":time.perf_counter()-clock,"round_lock_sha256":locksha,
        "training_ids":[r["md5"] for r in rows],"training_families":sorted({r["family"] for r in rows}),
        "training_charts":len(rows),"training_family_count":len({r["family"] for r in rows}),
        "training_primary_counts":dict(Counter(a for r in rows for a in r["primary"])),
        "active_error_charts":m["active_chart_count"],"active_error_families":m["active_family_count"],
        "rms":m["rms"].tolist(),"prior":prior(8).tolist(),"coefficients":beta.tolist(),
        "function_prior_gram":m["gram"].tolist(),"function_prior_gram_eigenvalues":m["gram_eigenvalues"].tolist(),
        "numerical_rank":m["numerical_rank"],"rank_tolerance":m["rank_tolerance"],"parameter_tiebreak":m["tiebreak"],
        "training_pivots":m["pivots"],"hard_matrix":a.tolist(),"hard_bound":b.tolist(),
        "hard_records":[m["constraint_records"][j] for j in hard],
        "soft_matrix":sa.tolist(),"soft_bound":sb.tolist(),"soft_weights":w.tolist(),
        "soft_records":[m["constraint_records"][j] for j in soft],"constant_relations":m["constant_relations"],
        "constant_failed_relations":sum(not r["satisfied"] for r in m["constant_relations"]),
        "optimizer_success":bool(result.success),"optimizer_status":int(result.status),"optimizer_message":str(result.message),
        "iterations":int(result.nit),"function_evaluations":int(result.nfev),"objective":float(result.fun),
        "max_primal_violation_points":violation,"maximum_coefficient_above_prior":above,"nonnegative_minimum":float(beta.min()),
        "finite":bool(np.isfinite(beta).all()),
        "solver_valid":bool(result.success and violation<=EPS and above<=1.e-12 and beta.min()>=0. and np.isfinite(beta).all()),
        "score_unit":SCORE_UNIT,"ordering_margin_points":.01,"prior_multiplier":PRIOR_MULTIPLIER,
        "loss_normalization":"equal total weight per training family with actual baseline errors; equal active chart and distinct failed relation within family",
        "upper_bounds_are_common_physical_coefficients_not_output_caps":True}
    return fitted,diagnostic
