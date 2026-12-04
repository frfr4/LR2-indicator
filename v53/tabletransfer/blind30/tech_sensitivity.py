"""동결된 TECH 접선 연장을 실제 원본에서 비교하고 집계만 공개한다."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import statistics
import subprocess

from review import AXES, KEY, evaluate, read_scores, score

HERE=Path(__file__).resolve().parent
V53=HERE.parents[1]
LEGACY_AXES=("NOTES","TECH","DELAY","JACK","CHORD","SCRATCH")
SEED="tech-saturation-diagnostic-v1/"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def percentile(numbers,q):
    v=sorted(numbers)
    p=q*(len(v)-1)
    i=int(p)
    return v[i]+(p-i)*(v[min(i+1,len(v)-1)]-v[i])


def leaders(scores,axes):
    peak=max(scores[k] for k in axes)
    return set(k for k in axes if scores[k]==peak)


def ranks(keys,base,test):
    delta=[test[k]["TECH"]-base[k]["TECH"] for k in keys]
    return dict(charts=len(keys), above=sum(v>1e-8 for v in delta),equal=sum(abs(v)<=1e-8 for v in delta),
                below=sum(v< -1e-8 for v in delta),
                median=round(statistics.median(delta),4),p90=round(percentile(delta,.9),4),maximum=round(max(delta),4),
                over_1000=[sum(s[k]["TECH"]>1000 for k in keys) for s in (base,test)],
                over_1500=[sum(s[k]["TECH"]>1500 for k in keys) for s in (base,test)],
                tech_leads=[sum("TECH" in leaders(s[k],AXES) for k in keys) for s in (base,test)])


def comparison(labels,base,test):
    reports=[]
    details=[]
    for s in (base,test):
        summary,detail=score(labels,s)
        details.append({r["id"]:r for r in detail})
        reports.append(summary["hits_and_denominators"]["주축_또는_결합"])
    flips={"gained":0,"lost":0}
    for r in labels:
        if r["scope"] not in ("overall","compound"):continue
        before,after=(group[r["id"]]["hit"] for group in details)
        flips["gained"]+=int(not before and after)
        flips["lost"]+=int(before and not after)
    return dict(base=reports[0],tangent=reports[1],**flips)


def compare_legacy(labels,base,test):
    pairs=[(bool(leaders(base[k],LEGACY_AXES)&y),bool(leaders(test[k],LEGACY_AXES)&y)) for k,y in labels.items()]
    return dict(n=len(pairs),base=sum(b for b,_ in pairs),tangent=sum(t for _,t in pairs),
                lost=sum(b and not t for b,t in pairs),gained=sum(t and not b for b,t in pairs))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    for key in ("private","probe","initial","revisions","out","public_summary"):
        cli.add_argument(key,type=Path)
    a=cli.parse_args()
    os.umask(0o077)
    if a.out.resolve().is_relative_to(V53.parent):raise ValueError("개인 계산 폴더는 저장소 밖에 둡니다")
    a.out.mkdir(parents=True,exist_ok=True)
    tt=a.private/"tabletransfer"
    with (tt/"native.tsv").open() as f:
        native={r["md5"]:{axis:float(r["axis_"+axis.lower().replace("-","")]) for axis in AXES}
                for r in csv.DictReader(f,delimiter="\t")}
    if len(native)!=6420:raise ValueError("고정 네이티브 카탈로그 개수 불일치")
    sample=sorted(native,key=lambda k:hashlib.sha256((SEED+k).encode()).digest())[:240]
    old_file=V53/"review/round1.tsv"
    with old_file.open() as f:
        old={r["md5"]:set(r["primary"].split("+")) for r in csv.DictReader(f,delimiter="\t") if r["primary"]}
    if len(old)!=97:raise ValueError("과거 판정 개수 불일치")
    high=json.loads((HERE/"tech_scale.json").read_text())["groups"]["all_native"]
    extremes=[r["md5"] for r in high["top_tech"]]+[high["highest_tech_when_it_leads"]["md5"]]
    public_before=read_scores(KEY)
    keys=sorted(set(sample)|set(old)|set(extremes)|set(public_before))
    sources=[tt/"charts",a.private/"identifiability-sources/charts",a.private/"identifiability-sources/external"]
    paths=[]
    for k in keys:
        path=next((d/(k+".bms") for d in sources if (d/(k+".bms")).exists()),None)
        if path is None or hashlib.md5(path.read_bytes()).hexdigest()!=k:
            raise ValueError("원본 MD5 누락 또는 불일치")
        paths.append(str(path))
    raw=subprocess.check_output([a.probe],input="\n".join(paths)+"\n",text=True)
    (a.out/"raw.tsv").write_text(raw)
    rows={r["md5"]:r for r in csv.DictReader(io.StringIO(raw),delimiter="\t")}
    if list(rows)!=keys:raise ValueError("재생 MD5 불일치")
    base={k:{ax:float(rows[k][ax]) for ax in AXES} for k in keys}
    changed={k:{**base[k],"TECH":float(rows[k]["alternative_tech"])} for k in keys}
    raw_error=max(float(r["max_baseline_error"]) for r in rows.values())
    display_error=max(abs(base[k][ax]-native[k][ax]) for k in keys for ax in AXES)
    if raw_error>=1e-8 or display_error!=0 or any(base[k]!=s for k,s in public_before.items()):
        raise ValueError("검증 결과가 실제 S 기준 및 동결 30개와 다릅니다")
    evaluate(a.initial,KEY,None)
    labels=json.loads(a.initial.read_text())["labels"]
    feedback=json.loads(a.revisions.read_text())
    if feedback["blind_labels_sha256"]!=digest(a.initial):
        raise ValueError("최초 판정 지문 불일치")
    updated={r["id"]:dict(r) for r in labels}
    for item in feedback["changes"]:
        r=updated[item["id"]]
        if r["md5"]!=item["md5"]:raise ValueError("정정 대상 MD5 불일치")
        for key in ("primary","secondary"):
            if "replace_"+key in item:r[key]=item["replace_"+key]
    initial=comparison(labels,base,changed)
    revised=comparison(list(updated.values()),base,changed)
    old_summary=compare_legacy(old,base,changed)
    archived_path=V53/"fingering/results/charts-v53s.tsv.gz"
    with gzip.open(archived_path,"rt") as f:
        archive={row[0]:dict(zip(AXES,map(float,row[1:9]))) for row in csv.reader(f,delimiter="\t") if row[0] in old}
    if set(archive)!=set(old) or any(archive[k]["TECH"]!=base[k]["TECH"] for k in old):
        raise ValueError("과거 점수 파일의 TECH 및 차분 교집합 불일치")
    archived_tangent={k:{**archive[k],"TECH":changed[k]["TECH"]} for k in old}
    archived_summary=compare_legacy(old,archive,archived_tangent)
    # Protected reviewer-specific rows are stored only in the private location.
    details={}
    for labelset,n in [(labels,"initial"),(list(updated.values()),"revised")]:
        details[n]={which:score(labelset,pred)[1] for which,pred in (("baseline",base),("tangent",changed))}
    (a.out/"reviews.json").write_text(json.dumps(details,ensure_ascii=False)+"\n")
    cards=[]
    for k in extremes:
        cards.append(dict(md5=k,tech_before=base[k]["TECH"],tech_after=changed[k]["TECH"],
                          leading_before=sorted(leaders(base[k],AXES)),leading_after=sorted(leaders(changed[k],AXES))))
    native_hash=hashlib.sha256("\n".join(keys).encode()).hexdigest()
    result=dict(new_fits=0,seed=SEED,unique_native=len(keys),raw_sha256=digest(tt/"native.tsv"),
                union_sha256=native_hash, all_native_display_error=display_error,
                independent_raw_baseline_max=raw_error,blind_30_axis_scores_matched=30*len(AXES),
                fixed_sets={key:ranks(v,base,changed) for key,v in
                            (("unlabelled_hash_sample",sample),("legacy",old),("blind30",public_before),("high",extremes))},
                legacy_six_axes=old_summary,legacy_archived_six_axes=archived_summary,
                blind30_initial_strict=initial,blind30_revised_strict=revised,
                high_diagnostic=cards)
    a.public_summary.write_text(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
