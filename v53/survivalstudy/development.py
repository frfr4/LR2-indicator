"""동결 후보의 개발 원곡군 별·오차층별 대조. 후보 선발에는 쓰지 않는다."""
import argparse
import json
from pathlib import Path
import numpy as np
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"rounds"))
import common


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("prepared","work","out"):p.add_argument(field,type=Path)
    a=p.parse_args()
    with np.load(a.prepared/"s_inputs.npz") as d:
        dev=d["dev"]
        y=d["Y"][dev]
        poor=d["L"][dev,36]
        md=d["md"][dev]
        family=d["family"][dev]
        titles=d["titles"][dev]
    tag=str(json.loads((a.work/"frozen.json").read_text())["choice"])
    summary=[];cases=[];sensitivity=[]
    for repeat in (0,1):
        path=a.work/f"oof-{repeat}.tsv"
        labels=np.loadtxt(path,usecols=0,skiprows=1,dtype=str)
        if not np.array_equal(md,labels):raise ValueError("차분 불일치")
        values=np.loadtxt(path,usecols=(2,3,4,5),skiprows=1)
        if not np.array_equal(values[:,0],values[:,2]):raise ValueError("EASY 변동")
        for name in ("hard","gap"):
            target=np.rint(100*y[:,1])
            preds=np.rint(100*values[:,[1,3]])
            if name=="gap":
                target=target-np.rint(100*y[:,0])
                preds-=np.rint(100*values[:,[0,2]])
            errors=np.abs(preds-target[:,None])*.01
            rating=y[:,1]
            bands=[("all",np.isfinite(target)),("<4",rating<4),("4..<15",(rating>=4)&(rating<15)),
                   ("15..<25",(rating>=15)&(rating<25)),("25..28",(rating>=25)&(rating<=28)),
                   (">28",rating>28)]
            for category,selection in [("all",np.isfinite(target)),("poor=10",poor==10.),
                                       ("10<poor<=20",(poor>10.)&(poor<=20.)),("poor>20",poor>20.)]:
                mask=selection & np.isfinite(target)
                if not mask.any():continue
                fam,idx,n=np.unique(family[mask],return_inverse=True,return_counts=True)
                delta=errors[mask,1]-errors[mask,0]
                totals=np.bincount(idx,weights=delta)
                m=n.sum()-n>0
                removed=(totals.sum()-totals[m])/(n.sum()-n[m])
                sensitivity.append([repeat,name,category,int(mask.sum()),len(fam),round(delta.mean(),6),
                                    round(float(removed.max()),6) if len(removed) else ""])
            for band,mask in bands:
                if not np.any(mask):continue
                sub=errors[mask];fam,rev=np.unique(family[mask],return_inverse=True)
                delta=np.bincount(rev,weights=sub[:,1]-sub[:,0]);counts=np.bincount(rev)
                rng=np.random.default_rng(531216)
                samples=rng.integers(0,len(fam),size=(2000,len(fam)))
                bounds=np.quantile(delta[samples].sum(1)/counts[samples].sum(1),[.025,.975])
                for j,model in enumerate(("S",tag)):
                    e=sub[:,j]
                    if name=="hard":
                        rated=rating[mask];limit=np.where(rated<25,.30,.20)
                        hits=int(np.sum((e<limit)&(rated<=28)));eligible=int(np.sum(rated<=28))
                    else:hits="";eligible=""
                    summary.append([repeat,name,band,model,len(e),len(fam),hits,eligible,*np.round(
                        [e.mean(),np.median(e),np.quantile(e,.90),e.max(),*bounds],6)])
            if name=="hard" and repeat==0:
                indices=np.flatnonzero(np.isfinite(target))
                change=errors[indices,1]-errors[indices,0]
                rank=np.argsort(change)
                for group,ix in [("개선",rank[:4]),("악화",rank[-4:][::-1]),
                                 ("절대오차",np.argsort(errors[indices,1])[-4:][::-1])]:
                    for i in indices[ix]:
                        cases.append([group,md[i],titles[i],y[i,1],preds[i,0]/100.,preds[i,1]/100.,
                                      *errors[i].round(4)])
    common.OUT=a.out
    common.save("development.tsv",["partition","target","hard_band","model","charts","families","strict_hits",
        "strict_eligible","mae","median","p90","maximum","delta_p025","delta_p975"],summary)
    common.save("influence.tsv",["partition","target","poor","charts","families","mae_delta","worst_delta_after_removing_one_family"],sensitivity)
    common.save("examples.tsv",["group","md5","title","hard_reference","S","candidate","S_error","candidate_error"],cases)


if __name__=="__main__":main()
