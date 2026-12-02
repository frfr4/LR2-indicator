"""Map independent motion profiles to observed best lamps without changing their axis scores."""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from study import Cohort, MAPPING, checked, official_entries, observations, outcomes, stars
from player_check import flags, latent
from demand import GROUPS, actions
from observed import GRID
from reference import GRADES, pressures
from profile import reference_for

SCENARIOS = ("keyboard","platter")
NAMES = ("bias","reference_player_ability","four_second_key_heads",*GROUPS)


def grade_features(raw, groups, refs, density, mapping):
    # Signs encode increasing success with skill, decreasing success with demand.
    columns = []
    for grade, ref in zip(GRADES, refs):
        pressure, _ = pressures(raw, groups, ref)
        n = len(raw)
        x = np.column_stack((np.ones(n),np.full(n,latent(grade,mapping)),
                             -np.log1p(density),-np.log1p(pressure)))
        columns.append(x)
    return np.stack(columns, axis=1)


def interpolate(x, theta, mapping):
    axis = latent(GRADES, mapping)
    if min(theta) < axis[0] or max(theta) > axis[-1]:
        raise ValueError("interpolation lies outside the supported skill range")
    lo = np.clip(np.searchsorted(axis, theta, side="right")-1,0,len(axis)-2)
    fraction = (theta-axis[lo])/(axis[lo+1]-axis[lo])
    return x[:,lo]*(1.-fraction[:,None]) + x[:,lo+1]*fraction[:,None]


def fit_two(x, counts, passed):
    total = counts.sum(1)
    n = counts[counts>0]
    y = passed[counts>0]/n
    # Saturating chart weight limits popularity bias. Each chart's observed
    # ability distribution within its own record set is retained.
    weight = (counts/(total[:,None]+30.))[counts>0]
    weight /= weight.sum()
    x = [m[counts>0] for m in x]
    def objective(beta):
        losses, grads = [], []
        for features in x:
            z = features @ beta
            losses.append(weight @ (np.logaddexp(0.,z)-y*z))
            grads.append((weight*(expit(z)-y)) @ features)
        diff = losses[0]-losses[1]
        smooth = np.sqrt(diff**2 + .0001**2)
        mix = .5*(1.+diff/smooth)
        penalty = .0003
        return (.5*(sum(losses)+smooth-.0001) + .5*penalty*(beta[1:] @ beta[1:]),
                mix*grads[0]+(1.-mix)*grads[1]+np.r_[0.,penalty*beta[1:]])
    result = minimize(objective, np.r_[0.,1.,np.full(len(NAMES)-2,.2)], jac=True,
                      method="L-BFGS-B", bounds=[(None,None)]+[(0.,None)]*(len(NAMES)-1),
                      options={"ftol":1e-12,"gtol":1e-7,"maxiter":500})
    if not result.success:
        raise RuntimeError(result.message)
    return result.x


def risk(p, n, success):
    brier = (success*(1-p)**2 + (n-success)*p**2).sum(1)
    count = n.sum(1)
    keep = count>0
    return dict(records=int(count.sum()), charts=int(keep.sum()),
                record_brier=round(float(brier.sum()/count.sum()),6) if keep.any() else None,
                chart_brier=round(float(np.mean(brier[keep]/count[keep])),6) if keep.any() else None)


def crossings(logits, mapping):
    position = (logits < 0).sum(1)
    i = np.arange(len(logits))
    lo = np.clip(position-1,0,len(GRADES)-2)
    l, r = logits[i,lo], logits[i,lo+1]
    knots = latent(GRADES, mapping)
    crossing = knots[lo]+(knots[lo+1]-knots[lo])*(-l)/np.maximum(1e-12,r-l)
    status = np.where(logits[:,0]>0,"below_3",np.where(logits[:,-1]<0,"above_26","inside"))
    return status, stars(np.clip(crossing,knots[0],knots[-1]),mapping)


def run(args):
    c = Cohort()
    labels, groups, keyboard, platter = actions(c.motion)
    mapping = np.array(json.loads(checked(args.mapping,MAPPING)))
    obs = observations(args.archive,c)
    official = official_entries(args.entries)
    gauge_rules = flags()
    valid = (GRID>=latent(3,mapping)) & (GRID<=latent(26,mapping))
    theta = GRID[valid]
    ability_band = np.rint(stars(theta,mapping)).astype(int)
    metrics, models, bands, threshold_rows, official_rows = {}, {}, [], [], []
    args.out.mkdir(exist_ok=True,parents=True)
    for gauge, lamp_col in (("hard",11),("easy",12)):
        (train_hist,test_hist),slope,_ = outcomes(c,official,obs,gauge)
        train, passed = (v[:,valid] for v in train_hist[:2])
        n, success = (v[:,valid] for v in test_hist[:2])
        grade_x = []
        for dev,raw in zip(SCENARIOS,(keyboard,platter)):
            refs = [reference_for(args.reference,labels,gauge,dev,g) for g in GRADES]
            grade_x.append(grade_features(raw,groups,refs,c.motion[:,22],mapping))
        if not all(np.isfinite(x).all() for x in grade_x):
            raise ValueError("unsupported action reference in this training run")
        grid_x = [interpolate(x,theta,mapping) for x in grade_x]
        beta = fit_two(grid_x,train,passed)
        models[gauge] = dict(coefficients=dict(zip(NAMES,beta.tolist())),ability_knots=latent(GRADES,mapping).tolist())
        scores = {}
        def assess(name,p):
            scores[name] = risk(p,n,success)
            for g in GRADES:
                select = ability_band==g
                if select.any():
                    r = risk(p[:,select],n[:,select],success[:,select])
                else:
                    r = dict(records=0,charts=0,record_brier=None,chart_brier=None)
                bands.append([gauge,name,g,*r.values()])
        for name,xx,gg in zip(SCENARIOS,grid_x,grade_x):
            assess(name,expit(xx@beta))
            logits = gg@beta
            assert (np.diff(logits,axis=1)>=-1e-9).all()
            status, skill = crossings(logits,mapping)
            truth = np.array([official.get(md,{}).get("clearDifficultyStarRatings",{}).get(gauge) for md in c.keys],float)
            old_holdout = np.array([c.reference.get(md,{}).get("group")=="held-out" for md in c.keys])
            usable = np.array([gauge != "easy" or not (gauge_rules.get(md,0)&8) for md in c.keys])
            status = np.where(usable,status,"gauge_impossible")
            for scope, include in (("all",usable),("old_holdout",usable & old_holdout)):
                for grade in GRADES:
                    mask = include & (truth>=grade) & (truth<grade+1) & (truth<=26.)
                    inside = mask & (status=="inside")
                    # A censored 50% threshold does not count as a verified match.
                    err = abs(np.round(100*skill[inside])-np.round(100*truth[inside]))
                    prev = abs(np.round(100*c.base[inside,lamp_col])-np.round(100*truth[inside]))
                    tol = 20 if grade>=25 else 30
                    official_rows.append([gauge,name,scope,grade,int(mask.sum()),int(inside.sum()),
                          int((err<tol).sum()),int((prev<tol).sum()),
                          round(float(np.median(err))/100,4) if len(err) else "",
                          round(float(np.median(prev))/100,4) if len(prev) else ""])
            for md,s,st in zip(c.keys,skill,status):
                threshold_rows.append([md,gauge,name,st,round(s,4) if st=="inside" else ""])
        assess("v53B_chart_lamp",expit(slope*(theta[None,:]-latent(c.base[:,lamp_col],mapping)[:,None])))
        # Same training and test observations for a control using only skill and density.
        ctrl = [m.copy() for m in grid_x]
        for m in ctrl:m[:,:,3:]=0.
        density_beta = fit_two(ctrl,train,passed)
        assess("only_skill_and_four_second_density",expit(ctrl[0]@density_beta))
        models[gauge]["density_control"] = dict(zip(NAMES[:3],density_beta[:3].tolist()))
        metrics[gauge] = scores
    (args.out/"skill-curve-model.json").write_text(json.dumps(models,indent=2)+"\n")
    (args.out/"skill-curve-validation.json").write_text(json.dumps(metrics,indent=2)+"\n")
    with (args.out/"skill-curve-bands.csv").open("w",newline="",encoding="utf8") as handle:
        w=csv.writer(handle,lineterminator="\n")
        w.writerow(["lamp","model","player_skill","records","charts","record_brier","chart_brier"])
        w.writerows(bands)
    with (args.out/"skill-curve-official.csv").open("w",newline="",encoding="utf8") as handle:
        w=csv.writer(handle,lineterminator="\n")
        w.writerow(["lamp","scenario","sample","lower_star","official_3_to_26","estimable_inside_3_to_26",
                    "passes_tolerance","v53b_passes_same_estimable","median_abs_error","v53b_median_abs_same_estimable"])
        w.writerows(official_rows)
    with (args.out/"skill-estimates.tsv.gz").open("wb") as dest:
        with gzip.GzipFile(fileobj=dest,mode="wb",mtime=0,filename="") as zipped:
            with io.TextIOWrapper(zipped,encoding="utf8",newline="") as stream:
                w=csv.writer(stream,delimiter="\t",lineterminator="\n")
                w.writerow(["md5","lamp","scenario","support","observed_lamp_50pct_skill"])
                w.writerows(threshold_rows)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("entries","mapping","archive","reference","out"):
        p.add_argument(name,type=Path)
    run(p.parse_args())
