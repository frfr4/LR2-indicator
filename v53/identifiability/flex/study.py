"""중첩 OOF S 잔차에 중앙 키 운지 선택으로 절약한 비용 하나만 추가한다."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
V53=HERE.parents[1]
sys.path.insert(0,str(V53/"rounds"))
import common


def physical(rows):
    return np.array([r.split("\t",2)[2].split() for r in rows],float).reshape(-1,6,2,7)


def read_tab(path):
    with path.open() as f: rows=f.read().splitlines()
    return np.array([r.split("\t",1)[0] for r in rows]),physical(rows)


def advantage(a):
    return ((a[:,:,:,4]-a[:,:,:,6])/a[:,:,:,0]).mean((1,2))


def metric(p,y):
    err=np.rint(p*100)-np.rint(y*100)
    values=np.abs(np.column_stack((err,err[:,1]-err[:,0])))/100
    summary=[]
    for j in range(3):
        t=np.isfinite(values[:,j]);e=values[t,j]
        strict=int(np.count_nonzero((np.abs(err[t,j])<np.where(y[t,j]<25,30,20))&(y[t,j]<=28))) if j<2 else 0
        summary.append([len(e),e.mean(),np.median(e),np.quantile(e,.9),e.max(),strict])
    return np.array(summary),values


def family_ci(difference,groups):
    t=np.isfinite(difference);diff=difference[t]
    fam,idx,n=np.unique(groups[t],return_inverse=True,return_counts=True)
    totals=np.bincount(idx,weights=diff)
    draws=np.random.default_rng(531307).integers(0,len(n),size=(2000,len(n)))
    return np.quantile(totals[draws].sum(1)/n[draws].sum(1),[.025,.975])


def ids_for_fit(ids,eligible,status,source):
    with status.open(encoding="utf8") as f:
        rows={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    matched=[]
    for md in ids[eligible]:
        r=rows.get(md)
        if not r or r["status"]!="exact":continue
        payload=(source/(md+".bms")).read_bytes()
        if hashlib.md5(payload).hexdigest()!=md or hashlib.sha256(payload).hexdigest()!=r["source_sha256"]:
            raise ValueError("검증 후 변경된 BMS")
        matched.append(md)
    return matched


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("prepared","status","sources","nested","binary","private","out"):
        cli.add_argument(key,type=Path)
    a=cli.parse_args()
    if a.private.resolve().is_relative_to(V53.parent):raise ValueError("저장소 외의 개인 폴더가 필요합니다")
    private=a.private.resolve();private.mkdir(exist_ok=True,parents=True)
    common.OUT=a.out.resolve();common.OUT.mkdir(exist_ok=True,parents=True)
    with np.load(a.prepared/"s_inputs.npz") as data:
        ids=data["md"];family=data["family"];dev=data["dev"];fold=data["fold"]
        y=data["Y"].copy()
    keep=dev & (fold!=4)
    if keep.sum()!=1640:raise ValueError("보호 분할 불일치")
    y[~keep]=np.nan
    nested=a.nested.resolve()
    manifest=json.loads((nested/"manifest.json").read_text())
    original=private/"clocks.tsv"
    cached=private/"clocks-meta.json"
    clock_identity=dict(binary=fingerprint(a.binary),input=fingerprint(a.prepared/"clocks"))
    expected=json.loads(cached.read_text()) if cached.exists() else {}
    if not original.exists() or expected!={**clock_identity,"table":fingerprint(original)}:
        with (a.prepared/"clocks").open("rb") as f, (private/"clock.part").open("wb") as dst:
            subprocess.run([a.binary],stdin=f,stdout=dst,check=True)
        (private/"clock.part").replace(original)
        common.dump(cached,{**clock_identity,"table":fingerprint(original)})
    all_ids,clock=read_tab(original)
    if not np.array_equal(ids,all_ids) or not np.isfinite(clock).all():raise ValueError("시계 입력 누락")
    selected=ids_for_fit(ids,keep,a.status,a.sources)
    keys=private/"selected.txt";keys.write_text("\n".join(selected)+"\n")
    source=private/"legal.tsv"
    with (private/"legal.part").open("wb") as f:
        subprocess.run([a.binary,a.sources,keys],stdout=f,check=True)
    (private/"legal.part").replace(source)
    raw_ids,raw=read_tab(source)
    if list(raw_ids)!=selected:raise ValueError("디코더 순서 불일치")
    take=np.isin(ids,raw_ids)
    if np.any(take&~keep) or not np.array_equal(clock[take,:,:,0:2],raw[:,:,:,0:2]):
        raise ValueError("타건/배치 대조 실패")
    f=np.zeros(len(keep));f[take]=advantage(raw)
    if f.min()<-1.e-10:raise ValueError("자유 배정이 고정 배정보다 어려움")
    feature_rows=[]
    for label,m in [("heads_only",clock),("verified_legal",raw)]:
        # All numerators are chart × physical conditions; they are repeated measurements.
        for device in [0,1]:
            vec=m[:,:,device]
            for k,order in enumerate(["1234567","7654321","1357246","6427531","1324657","7564231"]):
                v=vec[:,k];gain=(v[:,4]-v[:,6])/v[:,0]
                adaptive=(v[:,5]-v[:,6])/v[:,0]
                feature_rows.append([label,order,device,len(v),int(v[:,1].sum()),int(v[:,2].sum()),
                                     int(v[:,3].sum()),int((gain>1e-9).sum()),int((adaptive>1e-9).sum()),
                                     *np.round([gain.mean(),np.median(gain),np.quantile(gain,.90),gain.max()],6)])
    common.save("motion.tsv",["sample","lanes","device","charts","central_attacks","blocked_alternative_at_attacks",
                "blocked_while_held","gain_positive","better_than_best_legal_fixed","mean_gain","median_gain","p90_gain","max_gain"],feature_rows)
    details=[];fits=[];subsets=[];gates=[]
    for partition in ("select","confirm"):
        base=np.full_like(y,np.nan);candidate=base.copy()
        for k in range(4):
            name=f"{partition}{k}"
            path=nested/(name+".npz")
            if fingerprint(path)!=manifest["splits"][name]["sha256"]:raise ValueError("중첩 예측 해시 불일치")
            with np.load(path) as z: tr=z["train"];te=z["val"];prior=z["base"]
            if not np.array_equal(tr|te,keep) or set(family[tr])&set(family[te]):raise ValueError("곡군 누출")
            if np.isfinite(base[te]).any():raise ValueError("중복 평가")
            base[te]=prior[te];candidate[te]=prior[te]
            for j,g in enumerate(("easy","hard")):
                use=tr&take&np.isfinite(y[:,j])
                _,rev,counts=np.unique(family[use],return_inverse=True,return_counts=True)
                w=1/counts[rev];w/=w.sum()
                rms=np.sqrt(w@(f[use]**2))
                # One coefficient, zero intercept. With standardized RMS=1 and ridge=1.
                coef=float(np.sum(w*f[use]*(y[use,j]-prior[use,j]))/(2*rms**2)) if rms else 0.
                candidate[te,j]+=coef*f[te]
                fits.append([partition,k,g,int(use.sum()),len(counts),float(rms),coef,int(te.sum())])
        bm,be=metric(base[keep],y[keep]);cm,ce=metric(candidate[keep],y[keep])
        gates.append(bool((cm[:,1]<bm[:,1]).all() and (cm[:2,5]>=bm[:2,5]).all()))
        for j,g in enumerate(("easy","hard","gap")):
            low,high=family_ci(ce[:,j]-be[:,j],family[keep])
            for label,m in [("S",bm),("flex",cm)]:
                details.append([partition,label,g,int(m[j,0]),*np.round(m[j,1:5],6),
                                int(m[j,5]) if j<2 else "",round(low,6),round(high,6)])
            for band,bandmask in ([("all",keep)] if j==2 else [
                ("<4",y[:,j]<4),("4..<15",(y[:,j]>=4)&(y[:,j]<15)),
                ("15..<25",(y[:,j]>=15)&(y[:,j]<25)),("25..28",(y[:,j]>=25)&(y[:,j]<=28))]):
                t=bandmask[keep]&np.isfinite(be[:,j])
                if not t.any():continue
                row=[partition,g,band,int(t.sum())]
                for err in (be[t,j],ce[t,j]):
                    row.extend([round(err.mean(),6),int(np.sum(err<np.where(y[keep,j][t]<25,.30,.20))) if j<2 else ""])
                subsets.append(row)
        with (private/f"{partition}-oof.npz").open("wb") as dst:
            np.savez(dst,base=base,p=candidate)
    common.save("validation.tsv",["partition","model","gauge","charts","mae","median","p90","maximum","strict_hits",
                "delta_p025","delta_p975"],details)
    common.save("bands.tsv",["partition","gauge","band","charts","S_mae","S_hits","flex_mae","flex_hits"],subsets)
    common.save("fits.tsv",["partition","fold","gauge","eligible_train","families","rms","slope","evaluated"],fits)
    gap=f[take]-advantage(clock[take])
    decision=dict(model_count=1,outer_fits=16,eligible=all(gates),pass_by_partition=gates,
        nested_manifest=fingerprint(nested/"manifest.json"),source_list_sha256=fingerprint(keys),
        clock_sha256=clock_identity["input"],clock_charts=len(ids),source_verified=len(raw_ids),development_universe=int(keep.sum()),
        available_rated_easy=int(np.sum(take&np.isfinite(y[:,0]))),available_rated_hard=int(np.sum(take&np.isfinite(y[:,1]))),
        charts_with_contact_during_central_hold=int(np.sum((raw[:,:,:,3]>0).any((1,2)))),
        mean_legal_minus_head_gain=float(gap.mean()),max_absolute_legal_minus_head_gain=float(abs(gap).max()))
    common.dump(common.OUT/"decision.json",decision)
    print(json.dumps(decision,ensure_ascii=False))


if __name__=="__main__":main()
