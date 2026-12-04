"""같은 S 측정기로 현재 등급과 발광·오버조이 대응 범위의 다른 원곡을 비교한다."""
import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

from crosswalk import records
from grade_report import historic


def summarize(keys, values, family):
    by_family=defaultdict(list)
    for key in keys & values.keys():
        by_family[family[key]].append(values[key])
    return (sum(map(len,by_family.values())),len(by_family),
            median(median(v) for v in by_family.values()) if by_family else None)


def display(v):
    if v is None:
        return ""
    return round(v,4)


def main(root, entries, out, development_only=False):
    with (root/"splits.tsv").open() as f:
        splits={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    family={k:r["family"] for k,r in splits.items()}
    tables={t:records(root/"tables"/(t+".json")) for t in ("satellite","stella","insane","overjoy")}
    # 개발에 허용한 MD5만 램프별 별값을 사용한다.
    dev={k for k,r in splits.items() if r["role"] in ("historical_train","new_train")}
    published={}
    for r in json.loads(entries.read_bytes()):
        if r["entryType"]=="chart" and r["md5"] in dev:
            v=r["clearDifficultyStarRatings"]["easy"]
            if v is not None:
                published[r["md5"]]=float(v)
    with (root/"native.tsv").open() as f:
        native={r["md5"]:float(r["s_easy"]) for r in csv.DictReader(f,delimiter="\t")
                if int(float(r["gauge_easy_available"]))}
    with (out/"crosswalk.tsv").open() as f:
        guides={(r["table"],int(r["grade"])):r["founding_guide"] for r in csv.DictReader(f,delimiter="\t")}
    old=historic(root,"easy")
    name="peer-bands-development.tsv" if development_only else "peer-bands.tsv"
    with (out/name).open("w",newline="",encoding="utf8") as f:
        w=csv.writer(f,delimiter="\t",lineterminator="\n")
        w.writerow(["table","grade","reference","reference_grades","excluded_overlap_families",
                    "target_n","target_families","target_S_easy","ref_n","ref_families","ref_S_easy",
                    "S_difference","dev_ref_public_n","dev_ref_public_families","dev_ref_public_easy",
                    "dev_target_public_n","dev_target_public_families","dev_target_public_easy",
                    "dev_target_S_minus_public","dev_ref_S_minus_public","same_2020_easy_targets",
                    "same_2020_easy_target_families","same_2020_easy_reference_n","S_minus_2020_relative_to_peer"])
        for (t,g),desc in guides.items():
            if "☆" in desc:
                continue
            ref="overjoy" if "★★" in desc else "insane"
            end=list(map(int,re.findall(r"\d+",desc)))
            levels=set(str(i) for i in range(min(end),max(end)+1))
            target={k for k,v in tables[t].items() if v==str(g)}
            comp={k for k,v in tables[ref].items() if v in levels}
            if development_only:
                target &= dev
                comp &= dev
            tf={family[k] for k in target}
            excluded={family[k] for k in comp}&tf
            comp={k for k in comp if family[k] not in excluded}
            tg=summarize(target,native,family)
            rg=summarize(comp,native,family)
            # 출처별로 숫자가 있는 같은 차분에서만 signed difference 계산.
            residual={k:native[k]-published[k] for k in (target|comp)&native.keys()&published.keys()}
            tr=summarize(target,published,family)
            rr=summarize(comp,published,family)
            # 같은 과거 공개 EASY ±0.20 안의 대조 원곡을 찾아 S-과거값의 차이를 대조한다.
            # target과 참고군은 이미 원곡 단위로 겹치지 않는다.
            relative={}
            used=set()
            measured_comp=comp&native.keys()&old.keys()
            ref_residual={k:native[k]-old[k] for k in measured_comp}
            for k in target&native.keys()&old.keys():
                comparable={j for j in measured_comp if abs(round(100*old[j])-round(100*old[k]))<=20}
                if comparable:
                    used.update(comparable)
                    relative[k]=native[k]-old[k]-summarize(comparable,ref_residual,family)[2]
            matched=summarize(target,relative,family)
            w.writerow([t,g,ref,",".join(sorted(levels,key=int)),len(excluded),*map(display,tg),
                        *map(display,rg),display(tg[2]-rg[2]) if tg[2] is not None and rg[2] is not None else "",
                        *map(display,rr),*map(display,tr),display(summarize(target,residual,family)[2]),
                        display(summarize(comp,residual,family)[2]),
                        matched[0],matched[1],len(used),display(matched[2])])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("entries",type=Path)
    p.add_argument("results",type=Path)
    p.add_argument("--development-only",action="store_true",help="양쪽 모두 원곡군 감사에서 학습 가능 판정을 받은 차분으로 한정")
    a=p.parse_args()
    main(a.root,a.entries,a.results,a.development_only)
