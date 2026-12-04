"""동결 뒤 합성·원본 C++ 동치, 입력 순서, 구절 특징 제거를 개발 자료에서 검산한다."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
from train import (AXES, COLUMNS, arrays, candidate_prep, choices, controls, digest, evaluate,
                   load_role, np, synth_pairs, table)

def synthetic(records,b):
    # 40계열의 행 시각·폭·레인별 빈도·TOTAL은 동일하고 레인 순서만 다르다.
    at={(f,k,v):(s,x,float(x@b)) for f,k,v,s,x in records if f>=80}
    result={}
    for other in ("fixed","trill","cycle"):
        for name in ("S","candidate"):
            out=[]
            for f in range(80,120):
                for speed in (.98,1.,1.02):
                    s1,_,p1=at[f,"distributed",speed];s2,_,p2=at[f,other,speed]
                    out.append(s1[2]-s2[2] if name=="S" else p1-p2)
            d=np.array(out)
            result[f"distributed_minus_{other}_{name}"]=dict(lower=int((d<0).sum()),equal=int((d==0).sum()),
                   higher=int((d>0).sum()),median=float(np.median(d)),min=float(d.min()),max=float(d.max()))
    raw={k:[] for k in ("S_delay","candidate_delay","S_display_jack","crossing_carry")}
    peak_err=work_err=0.
    for f in range(80,120):
        for k in ("fixed","trill","cycle","distributed"):
            for sa,sb in ((.98,1.),(1.,1.02)):
                s1,x1,p1=at[f,k,sa];s2,x2,p2=at[f,k,sb]
                for group,val in (("S_delay",s2[2]-s1[2]),("candidate_delay",p2-p1),
                                  ("S_display_jack",s2[3]-s1[3]),("crossing_carry",x2[12]-x1[12])):
                    raw[group].append(val)
                peak_err=max(peak_err,float(np.max(abs(x2[1::3]-x1[1::3]*sb/sa))))
                work_err=max(work_err,float(np.max(abs(x2[2::3]-x1[2::3]*np.sqrt(sb/sa)))))
    result["speed_pairs"]={k:dict(n=len(vals),lower=sum(v<0 for v in vals),equal=sum(v==0 for v in vals),
                             higher=sum(v>0 for v in vals),min=min(vals)) for k,vals in raw.items()}
    result["speed_homogeneity_absolute_error"]=dict(action_peak_linear=peak_err,integral_sqrt_rate=work_err)
    return result

def cpp_audit(private,out,native,feat,b):
    weight=out/"prices.txt"
    weight.write_text(" ".join(format(float(x),".17g") for x in b)+"\n")
    expected={r["md5"]:float(r["DELAY"]) for r in table(out/"predictions.tsv")}
    def replay(mode,lines):
        raw=subprocess.run([out/"replay",weight,mode],input="".join(lines),capture_output=True,
                           text=True,check=True).stdout.splitlines()
        error=[abs(float(row.split()[1])-expected[row.split()[0]]) for row in raw]
        return dict(values=len(error),max_abs=max(error),different_hundredth=sum(
               round(float(r.split()[1])*100)!=round(expected[r.split()[0]]*100) for r in raw))
    all_keys=sorted(native)
    joined=replay("joined",(m+" "+" ".join(format(v,".17g") for v in [native[m][2],*feat[m][0]])+"\n"
                             for m in all_keys))
    paths={}
    for base in (private/"identifiability-sources/charts",private/"identifiability-sources/external",private/"tabletransfer/charts"):
        paths.update((f.stem,f) for f in base.glob("*.bms"))
    selected=sorted(all_keys,key=lambda m:hashlib.sha256(("phrases-native-independent/1/"+m).encode()).digest())[:96]
    direct=replay("native",(str(paths[m])+"\n" for m in selected))
    if joined["max_abs"]>1e-9 or direct["max_abs"]>1e-9:raise ValueError("C++ 재생 불일치")
    return dict(joined=joined,original_bms=direct,sample_method="lowest 96 SHA256(phrases-native-independent/1/ + md5)")

def main(a):
    os.umask(0o077)
    p=a.private;out=a.out;frozen=json.loads((out/"frozen.json").read_bytes())
    assert digest(out/"predictions.tsv")==frozen["predictions_sha256"]
    native,feat=arrays(p,out);records=controls(out);syn=synth_pairs(records)
    train,sel=(load_role(out.parent/"data",r,native,feat,False) for r in ("train","select"))
    split,pre=candidate_prep(train,syn)
    chosen=frozen["parameters"];b=np.array([frozen["weights"][n] for n in COLUMNS])
    nulls={}
    for tag,names in (("S_rescale",["s_delay"]),("physical_only",chosen[0][1:])):
        if not names:continue
        ablation=evaluate(train,sel,pre,split,(names,*chosen[1:]))
        nulls[tag]=ablation
    contributions={}
    for name,d in (("train",train),("select",sel)):
        old=d["s"][:,2]
        rescale=(b[0]-1)*old
        extra=d["x"][:,1:]@b[1:]
        contributions[name]={k:dict(mean=float(x.mean()),median=float(np.median(x)),max=float(x.max()))
                             for k,x in (("S_scale_change",rescale),("new_physical",extra))}
    with sqlite3.connect(out/("fit-"+frozen["version"]+".sqlite")) as db:
        fits=[json.loads(r) for r, in db.execute("select result from fits order by id")]
    separate={"motion_only":Counter(),"S_and_motion":Counter()}
    coefs=set()
    for r,c in zip(fits,choices(),strict=True):
        bucket=separate["S_and_motion" if c[0][0]=="s_delay" else "motion_only"]
        bucket["settings"]+=1
        bucket["delay_improves_both"]+=all(r[role]["pos"]>frozen["baseline"][role]["pos"] for role in ("oof","select"))
        bucket["controls_preserved_both"]+=all(r[role]["other"]>=frozen["baseline"][role]["other"] for role in ("oof","select"))
        bucket["tech_preserved_both"]+=all(r[role]["tech_lost"]==0 for role in ("oof","select"))
        bucket["delay_and_controls"]+=all(r[role]["pos"]>frozen["baseline"][role]["pos"] and
             r[role]["other"]>=frozen["baseline"][role]["other"] for role in ("oof","select"))
        coefs.add(tuple(round(x,9) for x in r["b"]))
    source_rows=table(out/"features.tsv")
    raw={n:dict(real_median=float(np.median([float(r[n]) for r in source_rows])),
                shuffled_median=float(np.median([float(r["shuffle_"+n]) for r in source_rows])))
         for n in ["distributed_peak","new_route_work","crossing_carry","fixed_jack_work","predictable_work"]}
    # 실물·합성 단위 관찰. 개인 및 보호군 주축·결과는 읽지 않는다.
    result=dict(frozen_file_sha256=digest(out/"frozen.json"),prediction_sha256=frozen["predictions_sha256"],
        feature_coverage=len(source_rows),diagnostic_refits=sum(len(split)+1 for _ in nulls),
        refit_ablation=nulls,coefficient_components=contributions,settings_by_gate=separate,
        distinct_final_coefficients_9_decimal=len(coefs),width_shuffle_features=raw,
        held_synthetic=synthetic(records,b),cpp=cpp_audit(p,out,native,feat,b))
    # bool의 합은 NumPy 정수일 수 있다.
    (out/"audit.json").write_text(json.dumps(result,indent=2,default=lambda v:v.item(),allow_nan=False)+"\n")

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ("private","out"):ap.add_argument(n,type=Path)
    main(ap.parse_args())
