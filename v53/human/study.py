"""All-chart human-demand experiment; outcome and specialist labels never enter inference."""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np
from scipy.special import expit
from scipy.stats import spearmanr

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"research"))
from cohort import AXES, PRIMARY, Cohort
from player_check import MAPPING, checked, latent, official_entries
from demand import GROUPS, actions
from observed import GRID, observations, outcomes, observed_threshold
from capacity import fit, predict


def stars(theta,mapping):
    s=np.interp(theta,mapping,np.arange(1,26))
    return s+np.minimum(0.,theta-mapping[0])/(mapping[1]-mapping[0])+np.maximum(0.,theta-mapping[-1])/(mapping[-1]-mapping[-2])


def scores(threshold,slope,count,success):
    p=expit(slope*(GRID[None,:]-threshold[:,None]))
    sq=(success*(1.-p)**2+(count-success)*p*p).sum(1)
    n=count.sum(1); mask=n>0
    return dict(player_weighted_brier=round(float(sq.sum()/n.sum()),6),
                chart_weighted_brier=round(float((sq[mask]/n[mask]).mean()),6))


def rank_test(c,axis,eligible=None):
    order=[GROUPS.index(AXES[a]) for a in PRIMARY];s=axis[:,order]
    result={}
    for name in ("NOTES","JACK","CHORD","DELAY","SCRATCH"):
        j=order.index(GROUPS.index(name))
        mask=np.array([name in v for v in c.labels])
        if eligible is not None:
            mask &= eligible
        values=s[mask]; ref=values[:,j,None]
        # A tied/zero action cannot earn credit by simply turning other axes off.
        top=(values>ref).sum(1)+(values==ref).sum(1)
        result[name]=[int(mask.sum()),int(np.sum((top<=1)&(ref[:,0]>0.))),int(np.sum((top<=2)&(ref[:,0]>0.)))]
    return result


def run(argv):
    argv.out.mkdir(exist_ok=True,parents=True)
    c=Cohort(); labels,groups,left,right=actions(c.motion)
    raw=(left,right); off=official_entries(argv.entries)
    mapping=np.array(json.loads(checked(argv.mapping,MAPPING)))
    obs=observations(argv.observations,c)
    all_results={}; all_models={}; profiles=[]
    grade_rows=[]
    # Control uses only key throughput, in the identical model family and split.
    density=c.motion[:,21:27][:,[0,1,2,4]]
    density_groups=np.array(["hand"]*density.shape[1])
    for gauge,col in (("hard",11),("easy",12)):
        hist,slope,report=outcomes(c,off,obs,gauge)
        train,passed,players=hist[0]; test,success,test_players=hist[1]
        actual,reliable=observed_threshold(train,passed,slope)
        validation,vreliable=observed_threshold(test,success,slope)
        model=fit(raw,groups,actual,reliable,train.sum(1))
        control=fit((density,density),density_groups,actual,reliable,train.sum(1))
        all_models[gauge]=dict(action_model=model,density_control=control,discrimination=slope)
        predictions=predict(raw,groups,model)
        throughput=predict((density,density),density_groups,control)[0][0]
        report.update(train_charts=int(reliable.sum()),training_players_with_records=players,
                      heldout_charts=int(sum(test.sum(1)>0)),heldout_players_with_records=test_players,
                      heldout_observations=int(test.sum()),heldout_charts_with_threshold=int(vreliable.sum()))
        report["validation"]={}
        for name,pred in (("throughput_only",throughput),("keyboard",predictions[0][0]),
                          ("platter",predictions[1][0]),("v53B_lamp",latent(c.base[:,col],mapping))):
            metric=scores(pred,slope,test,success)
            metric["spearman_vs_heldout_player_threshold"]=round(float(spearmanr(pred[vreliable],validation[vreliable]).statistic),5)
            metric["median_abs_threshold_error"]=round(float(np.median(abs(pred[vreliable]-validation[vreliable]))),5)
            report["validation"][name]=metric
        for device,(pred,axis) in zip(("keyboard","platter"),predictions):
            profiles.append((gauge,device,pred,axis))
            # HARD/EASY success alone does not identify every skill. Report positive
            # cross-checks before using action contributions as radar scores.
            report[device+"_specialists_n_top1_top2"]=rank_test(c,axis)
            report[device+"_inactive_actions"]=[g for n,g in enumerate(GROUPS) if not axis[:,n].any()]
            truth=np.array([off.get(k,{}).get("clearDifficultyStarRatings",{}).get(gauge) for k in c.keys],float)
            prior_test=np.array([c.reference.get(k,{}).get("group")=="held-out" for k in c.keys])
            shown=stars(pred,mapping)
            for name,scope in (("all_reference",np.ones(len(c.keys),bool)),("old_heldout",prior_test)):
                for grade in range(3,27):
                    mask=scope&(truth>=grade)&(truth<grade+1)
                    values=abs(shown[mask]-truth[mask])
                    grade_rows.append([gauge,device,name,grade,int(mask.sum()),
                        *([round(float(np.median(shown[mask])),3),round(float(np.median(values)),3),round(float(np.quantile(values,.9)),3)] if mask.any() else ["","",""])])
        report["device_difference_charts"]=int(np.sum(abs(predictions[0][0]-predictions[1][0])>1.e-8))
        all_results[gauge]=report
    (argv.out/"model.json").write_text(json.dumps(dict(features=labels,groups=groups.tolist(),models=all_models),indent=2)+"\n")
    (argv.out/"validation.json").write_text(json.dumps(all_results,indent=2)+"\n")
    with (argv.out/"reference-bands.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f,lineterminator="\n");w.writerow(["lamp","scenario","sample","lower_inclusive","n","median_star_estimate","median_abs_error","p90_abs_error"]);w.writerows(grade_rows)
    with (argv.out/"profiles.tsv").open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f,delimiter="\t",lineterminator="\n")
        w.writerow(["md5","gauge","scenario","estimated_star",*GROUPS])
        for gauge,device,pred,axis in profiles:
            for k,star,row in zip(c.keys,stars(pred,mapping),axis):
                w.writerow([k,gauge,device,f"{star:.3f}",*[f"{v:.4f}" for v in row]])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for arg in ("entries","mapping","observations","out"):cli.add_argument(arg,type=Path)
    run(cli.parse_args())
