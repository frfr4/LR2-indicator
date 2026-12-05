"""Fixed historical relative-role, specialist and all-band regression metrics."""
from collections import Counter
import numpy as np

AXES=("NOTES","TECH","DELAY","JACK","CHORD","STAMINA","SCRATCH","SOF-LAN")
SIX=(0,1,2,3,4,6)
TARGETS=(3,4,1)
PRESERVED=(0,2,5,6,7)
EPS=1.e-9


def finite(name,x,shape=None):
    x=np.asarray(x,dtype=float)
    if (shape is not None and x.shape!=shape) or not np.isfinite(x).all() or (x < -EPS).any():
        raise ValueError("Invalid nonnegative array "+name)
    return x


def family_weights(rows):
    count=Counter(r["family"] for r in rows)
    w=np.array([1./count[r["family"]] for r in rows]);return w/w.sum()


def primary_mask(rows):
    p=np.array([[AXES[j] in r["primary"] for j in SIX] for r in rows],bool)
    if not p.any(1).all():raise ValueError("Missing human primary")
    return p


def row_state(scores,rows):
    scores=finite("scores",scores,(len(rows),8)); s=scores[:,SIX];p=primary_mask(rows)
    high=s.max(1);ratio=s/np.maximum(1.,high[:,None]);strong=ratio>=.8-EPS
    hit=p[np.arange(len(rows)),s.argmax(1)]
    named_tied=((s>=high[:,None]-EPS)&p).any(1)
    each_strong=(strong|~p)
    allowed=np.array([[AXES[j] in (r["primary"]+r.get("secondary",[])) for j in SIX] for r in rows])
    strong_set=each_strong.all(1)&(allowed|~strong).all(1)
    best_primary=np.where(p,s,-np.inf).max(1);best_other=np.where(~p,s,-np.inf).max(1)
    regret=np.maximum(0.,best_other-best_primary)/np.maximum(1.,best_primary)
    declared_shortfall=np.where(p,np.maximum(0.,.8-ratio),0.)
    pair_rows=[];pair_ok=[];pair_regret=[]
    for i,r in enumerate(rows):
        for a in r["primary"]:
            for b in r.get("secondary",[]):
                if a==b:continue
                pa,pb=scores[i,AXES.index(a)],scores[i,AXES.index(b)]
                pair_rows.append((i,a,b));pair_ok.append(pa>pb+EPS)
                pair_regret.append(max(0.,pb-pa)/max(1.,pa))
    return dict(hit=hit,named_tied=named_tied,each_strong=each_strong,
                all_strong=each_strong.all(1),strong_set=strong_set,ratio=ratio,
                regret=regret,declared_shortfall=declared_shortfall,
                pair_rows=pair_rows,pair_ok=np.array(pair_ok,bool),pair_regret=np.array(pair_regret))


def spread(values,weight=None):
    x=np.asarray(values,dtype=float)
    if not len(x):return {"n":0}
    return {"n":len(x),"mean":float(np.mean(x) if weight is None else np.asarray(weight)@x),
            "p90":float(np.quantile(x,.9)),"max":float(x.max()),"min":float(x.min())}


def metric(scores,rows):
    if not rows:return {"charts":0,"families":0,"status":"unvalidated_empty_stratum"}
    s=row_state(scores,rows);p=primary_mask(rows);w=family_weights(rows)
    out={"charts":len(rows),"families":len({r["family"] for r in rows}),
         "winner_agreement":int(s["hit"].sum()),"any_named_tied_first":int(s["named_tied"].sum()),
         "all_declared_primary_within80":int(s["all_strong"].sum()),
         "legacy_strong_set_within_primary_or_secondary":int(s["strong_set"].sum()),
         "normalized_order_regret":spread(s["regret"],w),
         "declared_primary_shortfall":spread(s["declared_shortfall"].sum(1)/p.sum(1),w),
         "explicit_primary_secondary_pairs":len(s["pair_rows"]),
         "primary_above_secondary_pairs":int(s["pair_ok"].sum()),
         "explicit_pair_regret":spread(s["pair_regret"]),"declared_axes":{}}
    for i,j in enumerate(SIX):
        use=p[:,i]
        out["declared_axes"][AXES[j]]={"n":int(use.sum()),"within80":int(s["each_strong"][use,i].sum()),
                                         "ratio_to_six_axis_peak":spread(s["ratio"][use,i]),
                                         "shortfall_below80":spread(s["declared_shortfall"][use,i],
                                             family_weights([r for r,yes in zip(rows,use) if yes]) if use.any() else None)}
    for a in ("JACK","CHORD","TECH"):
        use=np.array([x==a or y==a for _,x,y in s["pair_rows"]],bool)
        out["explicit_pairs_involving_"+a]={"n":int(use.sum()),"correct":int(s["pair_ok"][use].sum()),
                                          "regret":spread(s["pair_regret"][use])}
    return out


def groups(rows,metadata):
    p=primary_mask(rows);n=len(rows)
    out={"all":np.ones(n,bool),"single_primary":p.sum(1)==1,"multiple_primary":p.sum(1)>1}
    for i,j in enumerate(SIX):out["primary_"+AXES[j]]=p[:,i]
    known=np.zeros(n,bool)
    for table,records in metadata.items():
        levels={r.get("md5",""):r.get("level") for r in records}
        bounds=((1,8),(9,16),(17,25)) if table=="insane" else ((0,4),(5,8),(9,12))
        for band,(lo,hi) in zip(("low","middle","high"),bounds):
            def inside(r):
                try:level=int(levels.get(r["md5"]))
                except (ValueError,TypeError):return False
                return lo<=level<=hi
            use=np.array([inside(r) for r in rows]);out[table+"_"+band]=use;known|=use
    out["source_band_unknown"]=~known
    return out


def evaluate(scores,rows,group):
    return {k:metric(scores[use],[r for r,yes in zip(rows,use) if yes]) for k,use in group.items()}


def compare(base,candidate,rows,group):
    b=evaluate(base,rows,group);c=evaluate(candidate,rows,group);bs=row_state(base,rows);cs=row_state(candidate,rows)
    failures=[]
    for key in ("hit","named_tied","each_strong","all_strong","pair_ok"):
        n=int(np.count_nonzero(bs[key]&~cs[key]))
        if n:failures.append({"gate":"no_new_"+key+"_failures","n":n})
    for name,old in b.items():
        if not old["charts"]:continue
        new=c[name]
        for key in ("winner_agreement","any_named_tied_first","all_declared_primary_within80",
                    "primary_above_secondary_pairs"):
            if new[key]<old[key]:failures.append({"group":name,"metric":key,"baseline":old[key],"candidate":new[key]})
        for kind in ("normalized_order_regret","declared_primary_shortfall","explicit_pair_regret"):
            for key in ("mean","p90","max"):
                if old[kind]["n"] and new[kind][key]>old[kind][key]+EPS:
                    failures.append({"group":name,"metric":kind+"."+key,"baseline":old[kind][key],"candidate":new[kind][key]})
        for axis,previous in old["declared_axes"].items():
            if not previous["n"]:continue
            proposed=new["declared_axes"][axis]
            if proposed["within80"]<previous["within80"]:
                failures.append({"group":name,"metric":"declared_"+axis+".within80",
                                 "baseline":previous["within80"],"candidate":proposed["within80"]})
            for key in ("mean","p90","max"):
                old_value,new_value=previous["shortfall_below80"][key],proposed["shortfall_below80"][key]
                if new_value>old_value+EPS:failures.append({"group":name,"metric":"declared_"+axis+".shortfall_below80."+key,
                                           "baseline":old_value,"candidate":new_value})
        for axis in ("JACK","CHORD","TECH"):
            kind="explicit_pairs_involving_"+axis
            previous,proposed=old[kind],new[kind]
            if not previous["n"]:continue
            if proposed["correct"]<previous["correct"]:
                failures.append({"group":name,"metric":kind+".correct","baseline":previous["correct"],"candidate":proposed["correct"]})
            for key in ("mean","p90","max"):
                old_value,new_value=previous["regret"][key],proposed["regret"][key]
                if new_value>old_value+EPS:failures.append({"group":name,"metric":kind+".regret."+key,"baseline":old_value,"candidate":new_value})
    return {"baseline":b,"candidate":c,"failures":failures,"passed":not failures}


def specialist_state(scores):
    scores=finite("specialists",scores);s=scores[:,SIX];j=scores[:,3]
    rank=1+(s>j[:,None]+EPS).sum(1)
    return {"tied_top1":rank==1,"top2":rank<=2,"within80":j>=.8*s.max(1)-EPS}


def specialist_compare(base,candidate):
    b=specialist_state(base);c=specialist_state(candidate)
    return {"charts":len(base),"meaning":"JACK registration-positive recovery; not a sole-primary truth",
            "baseline":{k:int(v.sum()) for k,v in b.items()},"candidate":{k:int(v.sum()) for k,v in c.items()},
            "lost_previously_passing":{k:int((b[k]&~c[k]).sum()) for k in b},
            "passed":all(not (b[k]&~c[k]).any() for k in b)}


def predictions(base,x,beta):
    base=finite("base",base);x=finite("features",x,(len(base),8));beta=finite("coefficients",beta,(8,))
    raw=np.column_stack((x[:,:2]@beta[:2],x[:,2:4]@beta[2:4],x[:,4:]@beta[4:]))
    out=base.copy();out[:,TARGETS]=np.floor(raw*100.+.5)/100.
    if not np.array_equal(out[:,PRESERVED],base[:,PRESERVED]):raise ValueError("A protected axis changed")
    return out,raw
