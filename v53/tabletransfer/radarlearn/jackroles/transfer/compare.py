"""동결된 같은 시각에 대한 두 버전의 역할 측정을 집계한다. 원시 타건 및 개인 경로는 쓰지 않는다."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics

ROLES = ("short_handoff","chord_core","long_anchor")


def compare(a,b):
    verify=("pair_manifest_sha256","support","eligible_families","matched_design_counts")
    if any(a[k]!=b[k] for k in verify) or len(a["pairs"])!=len(b["pairs"]):
        raise ValueError("동결된 모집단이나 매칭 명세가 바뀌었습니다")
    before_after={}
    for i,role in enumerate(ROLES):
        values=[]; event_diff=[]
        for left,right in zip(a["pairs"],b["pairs"]):
            for side in ("cj","jack_control"):
                p,q=left[side],right[side]
                for key in ("chartkey","range_rows","source_sha","description","local_recalculated"):
                    if p[key]!=q[key]:raise ValueError("두 버전의 비교 입력이 다릅니다")
                values.extend(q["native"][m][i]-v[i] for m,v in p["native"].items())
                event_diff.append(q["events"][i]-p["events"][i])
        before_after[role]=dict(views=len(values),lower=sum(v< -1e-9 for v in values),
                                equal=sum(abs(v)<=1e-9 for v in values),higher=sum(v>1e-9 for v in values),
                                max_abs_change=max(map(abs,values)),changed_event_count_sources=sum(v!=0 for v in event_diff))
    phrase=[r for r in b["pairs"] if r["selection"]=="phrase" and r["cj"]["source"]!="eo:4850"]
    differences={}
    for name in ("heads","chords","duration","median"):
        diff=[abs(r["cj"]["description"][name]-r["jack_control"]["description"][name]) for r in phrase]
        differences[name]={"median":statistics.median(diff),"max":max(diff)}
    return {**{k:b[k] for k in verify}, "versions":{v:{"native_sha256":s["native_sha256"],"five_packs":s["five_packs"],
                    "official_4850":s["official_4850"]} for v,s in (("v1",a),("v2",b))},
            "before_after":before_after,"matching_absolute_differences_24_pairs":differences,
            "case_examples_v2":[r for r in b["pairs"] if r["selection"]=="whole" or r["cj"]["source"]=="eo:4850"]}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1",type=Path)
    parser.add_argument("v2",type=Path)
    args=parser.parse_args()
    raws=[p.read_bytes() for p in (args.v1,args.v2)]
    report=compare(*(json.loads(x) for x in raws))
    report["private_results_sha256"]=[hashlib.sha256(x).hexdigest() for x in raws]
    print(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False))
