"""Development-only check of a second absolute-scale trial against v53B.

Two models estimate magnitude from physical measurements with no existing peak
as input. Only agreement outside their out-of-fold error changes the peak.
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from cohort import Cohort
from player_check import official_entries
from scale_study import trial


def main(entries, out):
    c=Cohort(); peak=c.base[:,:8].max(1)
    official=official_entries(entries)
    truth=np.array([official.get(k,{}).get("clearDifficultyStarRatings",{}).get("hard") for k in c.keys],float)
    _,reference,fit,_=trial(c,peak,truth)
    idx=np.flatnonzero(fit)
    cols=[8,10,11,12,16,17,18,19,20,21,22,23,27,28,29,33,34,35,39,40,41,45,46,47,57,58,59,64,76,88,107,108,110,116]
    x=np.log1p(np.maximum(0.,c.motion[idx][:,cols]))
    b=peak[idx]; h=truth[idx]; target=reference(h); prediction=np.zeros((len(b),2))
    for train,test in GroupKFold(5).split(x,groups=c.family[idx]):
        models=(make_pipeline(StandardScaler(),Ridge(alpha=50.)),
                HistGradientBoostingRegressor(loss="absolute_error",min_samples_leaf=30,max_leaf_nodes=12,
                                              l2_regularization=8,random_state=53))
        for j,model in enumerate(models):
            prediction[test,j]=model.fit(x[train],target[train]).predict(x[test])
    q=np.quantile(abs(prediction-target[:,None]),.80,axis=0)
    residual=prediction-b[:,None];lo=(h>=3)&(h<=5);hi=(h>=23)&(h<=24)
    with (out/"scale-consensus.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f);w.writerow(["uncertainty_multiplier","n","changed","mean_abs_radar_residual","median","p90","p95","hits_3_to_5","n_3_to_5","hits_23_to_24","n_23_to_24"])
        for factor in (None,0.,.5,1.,1.5,2.):
            v=b.copy()
            if factor is not None:
                up=np.maximum(0.,(residual-factor*q).min(1));down=np.minimum(0.,(residual+factor*q).max(1))
                v+=.5*(up+down)
            e=abs(v-target)
            w.writerow(["v53B" if factor is None else factor,len(idx),sum(v!=b),*np.round([e.mean(),*np.quantile(e,[.5,.9,.95])],2),
                        sum(lo&(v>=100)&(v<=200)),int(lo.sum()),sum(hi&(v>=700)&(v<=800)),int(hi.sum())])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("entries",type=Path);p.add_argument("out",type=Path)
    args=p.parse_args();args.out.mkdir(exist_ok=True,parents=True);main(args.entries,args.out)
