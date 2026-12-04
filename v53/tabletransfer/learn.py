"""표 내 원곡간 서열로 EASY 손동작 계수를 적합하고 동결한다."""
import argparse
import csv
import fcntl
import hashlib
import io
import sys
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit


TABLES = ("satellite", "stella", "insane", "overjoy")
CROSS = "cross_founding"
GUIDE = Path(__file__).resolve().parent/"results"/"crosswalk.tsv"
ARMS = ("absolute", "two_tables", "four_tables", "four_plus_guide")
ARM_TABLES = ((), TABLES[:2], TABLES, (*TABLES, CROSS))
ALLOWED = {"historical_train", "new_train"}


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp=path.with_suffix(path.suffix+".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def write_tsv(path, header, rows):
    f=io.StringIO()
    csv.writer(f,delimiter="\t",lineterminator="\n").writerows([header,*rows])
    atomic(path,f.getvalue().encode())


def write_json(path, data):
    atomic(path,(json.dumps(data,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())


def put_npz(path, **arrays):
    f=io.BytesIO()
    np.savez_compressed(f,**arrays)
    atomic(path,f.getvalue())


def records(path):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f,delimiter="\t"))


def table_labels(tables, aliases, n):
    out = np.full((n,len(TABLES)), np.nan)
    for j,table in enumerate(TABLES):
        levels=defaultdict(set)
        for row in json.loads((tables/(table+".json")).read_text(encoding="utf-8-sig")):
            key=str(row.get("md5","")).lower()
            if key not in aliases:
                continue
            value=str(row.get("level","")).strip()
            if re.fullmatch(r"\d+(?:\.0+)?",value):
                levels[aliases[key]].add(int(float(value)))
        for index, values in levels.items():
            if len(values)==1: out[index,j]=next(iter(values))
    return out


def resolve(root):
    split={r["md5"]:r for r in records(root/"splits.tsv")}
    native=records(root/"native.tsv")
    grouped=defaultdict(list)
    for r in native:
        md=r["md5"]
        if md in split:
            grouped[split[md]["chart_alias"]].append(r)
    if len({r["md5"] for r in native})!=len(native):
        raise ValueError("중복 네이티브 MD5")
    groups=sorted(grouped)
    chosen=[]
    alias_index={}
    for i,alias in enumerate(groups):
        rows=grouped[alias]
        chosen.append(min(rows,key=lambda r:(r["md5"]!=alias,r["md5"])))
        alias_index[alias]=i
    keys=np.array([r["md5"] for r in chosen])
    family=np.array([split[k]["family"] for k in keys])
    role=np.array([split[k]["role"] for k in keys])
    aliases={}
    for md,r in split.items():
        i=alias_index.get(r["chart_alias"])
        if i is not None:
            if family[i]!=r["family"] or role[i]!=r["role"]:
                raise ValueError("동등 차분에서 곡군/역할 불일치")
            aliases[md]=i
    return keys, family, role, split, aliases, chosen


def walkure(path, aliases, n):
    y=np.full(n,np.nan)
    values=defaultdict(set)
    for r in json.loads(path.read_text()):
        key=str(r.get("md5","")).lower()
        if key not in aliases or r.get("entryType")!="chart": continue
        value=(r.get("clearDifficultyStarRatings") or {}).get("easy")
        if value is not None and np.isfinite(float(value)):
            values[aliases[key]].add(float(value))
    for i,v in values.items():
        if len(v)==1:y[i]=next(iter(v))
    return y


def physical(rows):
    cols=[k for k in rows[0] if k.startswith("motion_")]
    motion=np.array([[float(r[k]) for k in cols] for r in rows])
    gain=np.array([float(r["gauge_gain"]) for r in rows])
    available=np.array([int(float(r["gauge_easy_available"]))!=0 for r in rows])
    if np.any(gain<=0.) or not np.isfinite(motion).all() or motion.min() < 0.:
        raise ValueError("잘못된 손동작·게이지 입력")
    return np.log1p(motion),np.log1p(1./gain),available,cols


def weights(family):
    _,i,n=np.unique(family,return_inverse=True,return_counts=True)
    w=1./n[i]
    return w/w.sum()


def split_fold(family, rep):
    return np.array([int.from_bytes(hashlib.sha256(f"table-v1/{rep}/{x}".encode()).digest()[:4],"big")%4 for x in family])


def graph(level,family,train,seed):
    """차분의 표 등급→인접/원격 상·하위 등급→상대 원곡→상대 차분."""
    eligible=np.flatnonzero(train & np.isfinite(level))
    by=defaultdict(lambda:defaultdict(list))
    for i in eligible: by[level[i]][family[i]].append(i)
    stages=sorted(by)
    families={v:np.array(sorted(by[v])) for v in stages}
    w=weights(family[eligible])
    observations=defaultdict(float)
    rng=np.random.default_rng(seed)
    for i,wi in zip(eligible,w):
        at=stages.index(level[i])
        groups=(stages[at-1:at] if at else [],stages[at+1:at+2],stages[:max(0,at-1)],stages[at+2:])
        rivals=[]
        for pool in groups:
            if not pool:continue
            for v in rng.permutation(pool):
                fam=families[v]
                if len(fam)==1 and fam[0]==family[i]:continue
                for _ in range(2):
                    index=int(rng.integers(len(fam)))
                    while fam[index]==family[i]:
                        index=int(rng.integers(len(fam)))
                    choices=by[v][fam[index]]
                    k=choices[int(rng.integers(len(choices)))]
                    rivals.append((i,k) if level[i]>v else (k,i))
                break
        for hi,lo in rivals: observations[(int(hi),int(lo))]+=wi/len(rivals)
    norm=sum(observations.values())
    if not norm:raise ValueError("비교 가능한 표 서열 누락")
    return {p:w/norm for p,w in observations.items()}


def guide_intervals():
    # Read only chart-independent founding guidance, never the intersection
    # population, quantiles or current overlap-grade counts.
    guide={}
    for r in records(GUIDE):
        name,grade,word=r["table"],int(r["grade"]),r["founding_guide"]
        if name=="satellite" and grade==0:continue
        source=TABLES.index(name)
        ref=3 if name=="stella" and grade>0 else 2
        limits=[int(x) for x in re.findall(r"\d+",word)]
        if not limits:raise ValueError("창설기 환산 범위 없음")
        value=(ref,min(limits),max(limits))
        if guide.setdefault((source,grade),value)!=value:raise ValueError("창설기 환산 충돌")
    return guide


def cross_connections(level, family, valid):
    for (source,grade),(ref,lo,hi) in guide_intervals().items():
        anchors=np.flatnonzero(valid & (level[:,source]==grade))
        if not len(anchors):continue
        for high_reference,accepted in ((True,level[:,ref]>=hi+2),(False,level[:,ref]<=lo-2)):
            pool=np.flatnonzero(valid & accepted)
            if len(pool):yield anchors,pool,high_reference


def cross_graph(level,family,valid,seed):
    rng=np.random.default_rng(seed)
    choices=defaultdict(list)
    for anchors,pool,high_reference in cross_connections(level,family,valid):
        by=defaultdict(list)
        for p in pool:by[family[p]].append(int(p))
        fam=np.array(sorted(by))
        for i in anchors:
            if len(fam)==1 and fam[0]==family[i]:continue
            for _ in range(4):
                k=int(rng.integers(len(fam)))
                while fam[k]==family[i]:k=int(rng.integers(len(fam)))
                group=by[fam[k]]
                opponent=group[int(rng.integers(len(group)))]
                choices[int(i)].append((opponent,int(i)) if high_reference else (int(i),opponent))
    indices=np.array(sorted(choices),int)
    if not len(indices):raise ValueError("훈련군에서 창설기 표간 비교가 없음")
    mass=defaultdict(float)
    for i,w in zip(indices,weights(family[indices])):
        for pair in choices[i]:mass[pair]+=w/len(choices[i])
    return mass


def cross_order(score,level,family,held_source=None):
    n=len(score); directions=np.zeros((n,n),bool)
    for anchors,pool,high_reference in cross_connections(level,family,np.isfinite(score)):
        if held_source is not None:
            anchors=anchors[held_source[anchors]]
            pool=pool[~held_source[pool]]
        for i in anchors:
            j=pool[family[pool]!=family[i]]
            if high_reference:directions[j,i]=True
            else:directions[i,j]=True
    # Conflicting directions from different memberships carry no unique
    # ordering target. Report their count; do not reward either direction.
    conflict=np.count_nonzero(np.triu(directions&directions.T,1))
    high,low=np.where(directions&~directions.T)
    if not len(high):return np.array([0.,0.,0.,0.,float(conflict)])
    mask=np.zeros(n,bool);mask[high]=True;mask[low]=True
    w=np.zeros(n);w[mask]=weights(family[mask])*mask.sum()
    v=(score[high]>score[low])+.5*(score[high]==score[low])
    mass=w[high]*w[low]
    return np.array([len(high),v.sum(),mass.sum(),mass@v,conflict])


def merge_graphs(graphs, tables):
    merged=defaultdict(lambda:[0.,0.])
    multiplicity=Counter()
    for tab in tables:
        multiplicity.update({tuple(sorted(p)) for p in graphs[tab]})
    effective=Counter()
    for tab in tables:
        for (hi,lo),w in graphs[tab].items():
            key=tuple(sorted((hi,lo)))
            weight=w/(len(tables)*multiplicity[key])
            merged[key][int(hi==key[1])]+=weight
            effective[tab]+=weight
    pair=np.array(list(merged),int)
    mass=np.array(list(merged.values()))
    mass/=mass.sum()
    audit=dict(unique_pairs=len(pair),table_pair_memberships=sum(multiplicity.values()),
               repeated_pairs=sum(v>1 for v in multiplicity.values()),opposed_pairs=int((mass.min(1)>0).sum()),
               per_table_unique={tab:len(graphs[tab]) for tab in tables},
               per_table_effective_weight={tab:effective[tab]/sum(effective.values()) for tab in tables})
    return pair,mass,audit


def solve(x,g,y,family,tr,table=None,base=None):
    w=weights(family[tr]);xt=x[tr];gt=g[tr];target=y[tr]
    # The public-only model learns EASY's nonnegative recovery price. Ranked
    # models share exactly that price, so relative information affects hand
    # movements and never redefines the gauge term.
    frozen=base is not None
    def objective(p):
        beta=p[1:-1]
        raw=p[0]+xt@beta+gt*p[-1]-target
        h=np.hypot(1.,raw)
        score=float(w@(h-1)+.05*(p[1:]@p[1:]))
        gradient=w*raw/h
        grad=np.r_[gradient.sum(),xt.T@gradient+.1*beta,gt@gradient+.1*p[-1]]
        if table is not None:
            pair,mass=table;s=x@beta
            a,b=pair.T
            d=s[a]-s[b]
            score+=float(mass[:,0]@np.logaddexp(0.,-d)+mass[:,1]@np.logaddexp(0.,d))
            e=(mass[:,0]+mass[:,1])*expit(d)-mass[:,0]
            diff=np.bincount(a,weights=e,minlength=len(s))-np.bincount(b,weights=e,minlength=len(s))
            grad[1:-1]+=x.T@diff
        return score,grad
    init=base.copy() if frozen else np.r_[np.average(target,weights=w),np.zeros(x.shape[1]+1)]
    bounds=[(None,None)]*(len(init)-1)+([(base[-1],base[-1])] if frozen else [(0.,None)])
    out=minimize(objective,init,jac=True,method="L-BFGS-B",bounds=bounds,
        options={"ftol":2e-12,"gtol":1e-7,"maxiter":1200,"maxls":40})
    if not out.success:raise ValueError("회귀적합 실패 "+str(out.message))
    return out.x,int(out.nit)


def fit_fold(raw,g,y,family,level,train,valid,seed,cache):
    if cache.exists():
        print("완료 묶음 재개",cache.name,flush=True)
        with np.load(cache) as z:return z["p"],json.loads(str(z["audit"]))
    anchors=train&np.isfinite(y)
    if anchors.sum()<30:raise ValueError("공개 EASY 기준점 부족")
    # Only outer-training allowed charts determine the feature transform.
    mu=raw[train].mean(0);sd=raw[train].std(0);sd[sd<1e-8]=1.
    gm=g[train].mean();gs=g[train].std() or 1.
    x=(raw-mu)/sd;gg=(g-gm)/gs
    graphs={tab:graph(level[:,j],family,train,seed+j) for j,tab in enumerate(TABLES)}
    graphs[CROSS]=cross_graph(level,family,train,seed+4)
    audit=dict(training_charts=int(train.sum()),anchors=int(anchors.sum()),families=len(set(family[train])),graphs={},iterations={})
    preds=[];coefs=[]
    for name,tables in zip(ARMS,ARM_TABLES):
        t=None
        if tables:
            pairs,mass,summary=merge_graphs(graphs,tables)
            t=(pairs,mass);audit["graphs"][name]=summary
        beta,it=solve(x,gg,y,family,anchors,t,coefs[0] if tables else None)
        coefs.append(beta);audit["iterations"][name]=it
        preds.append(beta[0]+x[valid]@beta[1:-1]+gg[valid]*beta[-1])
    p=np.array(preds).T
    put_npz(cache,p=p,mu=mu,sd=sd,gmean=gm,gsd=gs,coef=np.array(coefs),audit=json.dumps(audit))
    print("네 모형 적합 완료",cache.name,"차분",int(train.sum()),"공개 기준",int(anchors.sum()),flush=True)
    return p,audit


def ordering(score,level,groups):
    """동일 표 다른 등급·원곡 전수, 동률 1/2. 원곡별 가중치도 산출."""
    take=np.isfinite(score)&np.isfinite(level)
    s=score[take];stage=level[take];f=groups[take]
    if not len(f):return np.zeros(8)
    w=weights(f);w*=len(f)
    total=np.zeros(8)
    for v in np.unique(stage):
        high=np.flatnonzero(stage==v);low=np.flatnonzero(stage<v)
        for start in range(0,len(high),48):
            h=high[start:start+48]
            comp=s[h,None]-s[low]
            count=(comp>0)+.5*(comp==0)
            ok=f[h,None]!=f[low]
            ww=w[h,None]*w[low]*ok
            near=(stage[low]==v-1)
            total+=np.array([ok.sum(),(count*ok).sum(),ww.sum(),(ww*count).sum(),((comp==0)&ok).sum(),
                ok[:,near].sum(),ww[:,near].sum(),(ww[:,near]*count[:,near]).sum()])
    return total


def metrics(score,y):
    t=np.isfinite(score)&np.isfinite(y)
    e=np.abs(np.rint(score[t]*100)-np.rint(y[t]*100))
    allowed=y[t]<=28
    return dict(n=int(t.sum()),mae=float(e.mean()/100),median=float(np.median(e)/100),
        p90=float(np.quantile(e,.9)/100),worst=float(e.max()/100),
        strict=int((allowed&(e<np.where(y[t]<25,30,20))).sum()),strict_eligible=int(allowed.sum()))


def gates(a,b,x,z):
    return b["mae"]<a["mae"] and b["strict"]>=a["strict"] and b["p90"]<=a["p90"] and z>x


def baseline_oof(keys, aliases, d, nested, split):
    with np.load(d) as z:md=z["md"];fold=z["fold"]
    out=np.full(len(keys),np.nan)
    with (nested/"manifest.json").open() as f:manifest=json.load(f)
    for k in range(4):
        name=f"select{k}"
        path=nested/(name+".npz")
        if sha(path)!=manifest["splits"][name]["sha256"]:raise ValueError("기존 S OOF 해시")
        with np.load(path) as z:
            use=z["val"];base=z["base"]
        for idx in np.flatnonzero(use):
            key=str(md[idx]);i=aliases.get(key)
            if i is not None and split[key]["blocked_folds"]==str(fold[idx]) and key==keys[i]:
                out[i]=base[idx,0]
    return out


def freeze(root, inputs, prepared, nested, output):
    source_at_read=sha(root/"native.tsv")
    signed_split=json.loads((root/"split-manifest.json").read_text())
    if signed_split["split_sha256"]!=sha(root/"splits.tsv"):
        raise ValueError("연결 원곡 분할 서명 불일치")
    ids,family,role,split,aliases,rows=resolve(root)
    keep=np.isin(role,list(ALLOWED)); allowed={k:i for k,i in aliases.items() if keep[i]}
    if set(family[keep])&set(family[~keep]):raise ValueError("보호 원곡 누출")
    tables=root/"tables";level=table_labels(tables,allowed,len(ids))
    y=walkure(inputs/"entries.json",allowed,len(ids))
    raw,g,available,cols=physical(rows)
    y[~available]=np.nan
    if np.isfinite(y[~keep]).any() or np.isfinite(level[~keep]).any():raise ValueError("보호 정답 누출")
    paths=[Path(__file__),GUIDE,root/"splits.tsv",root/"native.tsv",inputs/"entries.json",prepared/"s_inputs.npz",
           nested/"manifest.json",*[tables/(t+".json") for t in TABLES]]
    identity={p.name:sha(p) for p in paths}
    if signed_split["split_sha256"]!=identity["splits.tsv"]:
        raise ValueError("처리 중 원곡군 연결 성분이 변경되었습니다")
    if source_at_read!=identity["native.tsv"]:
        raise ValueError("계산 중 네이티브 입력이 교체되었습니다. 고정 스냅샷으로 재실행하세요")
    cache=root/"learning"/hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
    cache.mkdir(parents=True,exist_ok=True)
    oof=baseline_oof(ids,allowed,prepared/"s_inputs.npz",nested,split)
    walk=[];ranks=[];cross_rows=[];log=[];paired=[];passes=defaultdict(list)
    fit_count=0
    for rep in range(2):
        folds=split_fold(family,rep)
        pred=np.full((len(ids),len(ARMS)),np.nan)
        for k in range(4):
            train=keep&(folds!=k);valid=keep&(folds==k)
            p,a=fit_fold(raw,g,y,family,level,train,valid,531700+4*rep+k,cache/f"fold-{rep}-{k}.npz")
            pred[valid]=p;log.append(dict(partition=rep,fold=k,**a));fit_count+=len(ARMS)
        stats={};scores={}
        for j,name in enumerate(ARMS):
            values=metrics(pred[:,j],y)
            stats[name]=values
            walk.append([rep,name,"absolute","all",*values.values()])
            overlay=oof+pred[:,j]-pred[:,0]
            if np.any(np.isfinite(overlay)&np.isfinite(y)):
                walk.append([rep,name,"historical_legacy_oof","all",*metrics(overlay,y).values()])
            for band,limit in [("<4",y<4),("4..<15",(y>=4)&(y<15)),("15..<25",(y>=15)&(y<25)),("25..28",(y>=25)&(y<=28)),(">28",y>28)]:
                if np.any(keep&limit):walk.append([rep,name,"absolute",band,*metrics(pred[limit,j],y[limit]).values()])
            for t,tab in enumerate(TABLES):
                c=sum((ordering(pred[folds==k,j],level[folds==k,t],family[folds==k]) for k in range(4)),np.zeros(8))
                if c[2]<=0:raise ValueError("개발 표 내 검증 원곡쌍 누락 "+tab)
                scores[name,tab]=c[3]/c[2]
                ranks.append([rep,name,tab,int(c[0]),c[1]/c[0],scores[name,tab],int(c[4]),int(c[5]),c[7]/c[6] if c[6] else None])
            cross=sum((cross_order(pred[folds==k,j],level[folds==k],family[folds==k]) for k in range(4)),np.zeros(5))
            scores[name,CROSS]=cross[3]/cross[2] if cross[2] else np.nan
            cross_rows.append([rep,name,int(cross[0]),cross[1]/cross[0] if cross[0] else None,
                               scores[name,CROSS],int(cross[4])])
        for mode,reference in (("absolute",pred[:,0]),("historical_legacy_oof",oof)):
            ok=np.isfinite(reference)&np.isfinite(y)
            if not np.any(ok):continue
            err=np.abs(np.rint(reference[ok]*100)-np.rint(y[ok]*100))/100
            _,group_index,group_n=np.unique(family[ok],return_inverse=True,return_counts=True)
            draws=np.random.default_rng(531723).integers(0,len(group_n),size=(2000,len(group_n)))
            for j,name in enumerate(ARMS[1:],1):
                p=reference[ok]+(pred[ok,j]-pred[ok,0])
                delta=np.abs(np.rint(p*100)-np.rint(y[ok]*100))/100-err
                pergroup=np.bincount(group_index,weights=delta)
                lo,hi=np.quantile(pergroup[draws].sum(1)/group_n[draws].sum(1),[.025,.975])
                paired.append([rep,name,mode,int(ok.sum()),len(group_n),delta.mean(),lo,hi])
        for name,tabs in zip(ARMS[1:],ARM_TABLES[1:]):
            within=[t for t in tabs if t!=CROSS]
            passed=gates(stats["absolute"],stats[name],np.mean([scores["absolute",t] for t in within]),
                         np.mean([scores[name,t] for t in within]))
            if CROSS in tabs:
                prior=stats["four_tables"];now=stats[name]
                passed=passed and scores[name,CROSS]>scores["four_tables",CROSS] and (
                    now["mae"]<=prior["mae"] and now["strict"]>=prior["strict"] and now["p90"]<=prior["p90"])
            passes[name].append(bool(passed))
        put_npz(cache/f"oof-{rep}.npz",md=ids[keep],p=pred[keep],legacy_s_oof=oof[keep])
    full=np.ones(len(ids),bool)
    all_pred,a=fit_fold(raw,g,y,family,level,keep,full,531799,cache/"final.npz")
    log.append(dict(partition=-1,fold=-1,**a));fit_count+=len(ARMS)
    # Minimal re-inference package. Ranking table IDs, levels and public
    # recommendations do not participate in model application.
    model_file=root/"frozen-easy-model.npz"
    with np.load(cache/"final.npz") as model:
        deploy={k:model[k] for k in ("mu","sd","gmean","gsd","coef")}
    put_npz(model_file,features=np.array(cols),recipes=np.array(ARMS),**deploy)
    recomputed=((raw-deploy["mu"])/deploy["sd"])@deploy["coef"][:,1:-1].T
    recomputed+=np.outer((g-deploy["gmean"])/deploy["gsd"],deploy["coef"][:,-1])
    recomputed+=deploy["coef"][:,0]
    if np.max(np.abs(recomputed-all_pred))>1e-10:
        raise ValueError("동결 모형 재추론 불일치")
    se=np.array([float(r["s_easy"]) for r in rows]);sh=np.array([float(r["s_hard"]) for r in rows])
    frozen=root/"frozen-predictions.tsv"
    predictions=[]
    for md,i in sorted(aliases.items()):
        v=all_pred[i]
        # Subtract identical gauge terms; retain exact raw S on unavailable EASY.
        transfer=np.where(available[i],se[i]+(v[1:]-v[0]),se[i])
        predictions.append([md,ids[i],*v,se[i],sh,*transfer,sh])
    write_tsv(frozen,["md5","feature_md5","matched_easy","two_easy","four_easy","guide_easy","s_easy","s_hard",
                      "candidate_two_easy","candidate_four_easy","candidate_guide_easy","candidate_hard"],predictions)
    out=output
    write_tsv(out/"walkure.tsv",["partition","recipe","prediction","band",*next(iter(stats.values())).keys()],walk)
    write_tsv(out/"table-order.tsv",["partition","recipe","table","different_family_pairs","order_accuracy","family_order_accuracy","ties","adjacent_pairs","adjacent_family_accuracy"],ranks)
    write_tsv(out/"paired.tsv",["partition","recipe","reference","charts","families","delta_mae","family_p025","family_p975"],paired)
    write_tsv(out/"cross-order.tsv",["partition","recipe","different_family_pairs","accuracy","family_order_accuracy","conflicting_pairs"],cross_rows)
    write_json(out/"fits.json",log)
    chosen=next((k for k in ("four_plus_guide","four_tables","two_tables") if all(passes[k])),None)
    record=dict(adopted_for_external_check=chosen,development_pass=dict(passes),historical_808_targets_used=0,
        original_fold4_targets_used=0,new_holdout_targets_used=0,motion_features=len(cols),
        independent_configurations=4,table_hypotheses=3,cv_fits=32,full_fits=4,logical_fits=fit_count,
        aliases_native=len(ids),raw_prediction_rows=len(predictions),training_roles=sorted(ALLOWED),
        training_evidence={t:int(np.isfinite(level[:,j]).sum()) for j,t in enumerate(TABLES)},
        training_easy_charts=int(np.isfinite(y).sum()),
        train_by_role={r:int(np.sum(role==r)) for r in sorted(ALLOWED)},
        train_families=len(set(family[keep])),
        per_table_easy_overlap={t:int(np.sum(np.isfinite(y)&np.isfinite(level[:,j]))) for j,t in enumerate(TABLES)},
        inputs=identity,model_sha256=sha(model_file),predictions_sha256=sha(frozen))
    write_json(out/"freeze.json",record)
    print(json.dumps({k:record[k] for k in ("adopted_for_external_check","development_pass","training_evidence","training_easy_charts","predictions_sha256")}),flush=True)


def evaluate_frozen():
    """보호표는 동결 파일의 서명과 보호 역할을 확인한 별도 명령에서만 연다."""
    cli=argparse.ArgumentParser()
    cli.add_argument("stage",choices=["holdout"])
    cli.add_argument("root",type=Path)
    cli.add_argument("freeze",type=Path)
    cli.add_argument("inputs",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--role",choices=["new_holdout","historical_fold4","historical_808"],default="new_holdout")
    cli.add_argument("--rank-only",action="store_true",help="Walkure 정답 파일의 내용과 해시를 읽지 않습니다")
    args=cli.parse_args()
    root=args.root.resolve()
    decision=json.loads(args.freeze.read_text())
    path=root/"frozen-predictions.tsv"
    if sha(path)!=decision["predictions_sha256"] or sha(root/"splits.tsv")!=decision["inputs"]["splits.tsv"]:
        raise ValueError("후보/분할 동결 해시 불일치")
    if args.role!="new_holdout" and decision["adopted_for_external_check"] is None:
        raise ValueError("개발 탈락으로 기존 보호군 평가 범위 밖")
    if args.role!="new_holdout":
        # A weaker standalone estimator can benefit from supervision while
        # adding its learned cost change makes the deployed S worse.
        source=args.freeze.with_name("walkure.tsv")
        passed=decision["adopted_for_external_check"]
        rows={(int(r["partition"]),r["recipe"]):r for r in records(source)
              if r["band"]=="all" and r["prediction"]=="historical_legacy_oof"}
        for rep in range(2):
            before=rows[rep,"absolute"];after=rows[rep,passed]
            if float(after["mae"])>=float(before["mae"]) or int(after["strict"])<int(before["strict"]) or (
               float(after["p90"])>float(before["p90"])):
                raise ValueError("S 전이의 개발 MAE·엄격 적중·90백분위 기준 미달. 기존 보호군 평가를 닫습니다")
    split={r["md5"]:r for r in records(root/"splits.tsv")}
    predictions={}
    aliases={}
    frozen_rows=records(path)
    for r in frozen_rows:
        k=r["md5"]
        if split[k]["role"]!=args.role:continue
        rep=r["feature_md5"]
        if rep not in predictions:predictions[rep]=r
        aliases[k]=rep
    reps=sorted(predictions)
    if not reps:raise ValueError("원본 동결 예측 없음")
    idx={k:i for i,k in enumerate(reps)}
    mapping={k:idx[rep] for k,rep in aliases.items()}
    family=np.array([split[k]["family"] for k in reps])
    for name in TABLES:
        if sha(root/"tables"/(name+".json"))!=decision["inputs"][name+".json"]:raise ValueError("표 변경")
    lev=table_labels(root/"tables",mapping,len(reps))
    if sha(GUIDE)!=decision["inputs"][GUIDE.name]:raise ValueError("창설기 안내 소스 변경")
    labels=["matched_easy","two_easy","four_easy","guide_easy","s_easy","candidate_two_easy","candidate_four_easy","candidate_guide_easy"]
    if args.role!="new_holdout":
        label={"two_tables":"two","four_tables":"four","four_plus_guide":"guide"}[decision["adopted_for_external_check"]]
        labels=["matched_easy",label+"_easy","s_easy","candidate_"+label+"_easy"]
    metric_rows=[];cross_rows=[]
    for name in labels:
        score=np.array([float(predictions[k][name]) for k in reps])
        c=cross_order(score,lev,family)
        cross_rows.append([args.role,name,int(c[0]),c[1]/c[0] if c[0] else None,c[3]/c[2] if c[2] else None,int(c[4])])
        for j,t in enumerate(TABLES):
            n,good,weight,wgood,ties,near,nweight,ngood=ordering(score,lev[:,j],family)
            metric_rows.append([args.role,name,t,int(np.isfinite(lev[:,j]).sum()),int(n),
                                float(good/n) if n else None,float(wgood/weight) if weight else None,int(ties),int(near),float(ngood/nweight) if nweight else None])
    write_tsv(args.out/"order.tsv",["role","prediction","table","charts","different_family_pairs","accuracy",
                    "family_order_accuracy","ties","adjacent_pairs","adjacent_family_accuracy"],metric_rows)
    write_tsv(args.out/"cross-order.tsv",["role","prediction","different_family_pairs","accuracy","family_order_accuracy","conflicting_pairs"],cross_rows)
    if args.role=="new_holdout":
        # Only the focal SL/ST chart has to be genuinely unseen. References
        # are fixed training-family charts of the locally calibrated ordinal
        # tables. Keep this denominator separate from new--new pairs.
        combined={}
        allowed_alias={}
        for r in frozen_rows:
            key=r["md5"]
            if split[key]["role"] not in ALLOWED|{"new_holdout"}:continue
            rep=r["feature_md5"]
            combined.setdefault(rep,r)
            allowed_alias[key]=rep
        items=sorted(combined)
        idmap={k:i for i,k in enumerate(items)}
        level=table_labels(root/"tables",{k:idmap[v] for k,v in allowed_alias.items()},len(items))
        held=np.array([split[k]["role"]=="new_holdout" for k in items])
        family2=np.array([split[k]["family"] for k in items])
        anchored=[]
        for name in labels:
            score=np.array([float(combined[k][name]) for k in items])
            c=cross_order(score,level,family2,held)
            anchored.append([name,int(c[0]),c[1]/c[0] if c[0] else None,c[3]/c[2] if c[2] else None,int(c[4])])
        write_tsv(args.out/"cross-order-training-reference.tsv",["prediction","one_held_endpoint_pairs","accuracy",
                  "family_order_accuracy","conflicting_pairs"],anchored)
    absolute=[]
    if decision["adopted_for_external_check"] and not args.rank_only:
        if sha(args.inputs/"entries.json")!=decision["inputs"]["entries.json"]:raise ValueError("Walkure 입력 변경")
        y=walkure(args.inputs/"entries.json",mapping,len(reps))
        for name in labels:
            s=np.array([float(predictions[k][name]) for k in reps])
            if np.isfinite(y).any():absolute.append([args.role,name,*metrics(s,y).values()])
    write_tsv(args.out/"walkure.tsv",["role","prediction","charts","mae","median","p90","worst","strict","strict_eligible"],absolute)
    write_json(args.out/"decision.json",dict(role=args.role,charts=len(reps),families=len(set(family)),
        source_predictions=decision["predictions_sha256"],loaded_absolute_targets=bool(decision["adopted_for_external_check"]) and not args.rank_only,
        further_training=False))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("root","inputs","prepared","nested","out"):cli.add_argument(name,type=Path)
    args=cli.parse_args()
    root=args.root.resolve()
    if root.is_relative_to(Path(__file__).resolve().parents[2]):raise ValueError("개인 폴더를 저장소 밖에 지정하세요")
    with (root/"learn.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        freeze(root,args.inputs,args.prepared,args.nested,args.out)


if __name__=="__main__":
    if sys.argv[1:2]==["holdout"]:
        evaluate_frozen()
    else:
        main()
