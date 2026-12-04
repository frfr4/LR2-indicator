"""여러 옛 원곡 연결을 합쳐 앞선 보호곡과 이번 질문곡을 제외하고 외부 표식을 확인한다."""
from collections import Counter,defaultdict
import csv
import importlib.util
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
TABLE=HERE.parents[2]
sys.path.insert(0,str(TABLE/"fingerqueue/validation"))
from cohorts import Families,table
spec=importlib.util.spec_from_file_location("prior_runs",TABLE/"radarlearn/jackruns/model/train.py")
runs=importlib.util.module_from_spec(spec)
spec.loader.exec_module(runs)


def panel(private):
    d=private/"radarlearn-20261204/data"
    train,select,_=runs.cohorts(d)
    base=set(train)|set(select)
    protected=set()
    graph=Families()
    old=table(private/"tabletransfer/splits.tsv")
    for r in old:
        graph.join(r["md5"],"gauge/"+r["family"])
        if r["role"] in {"historical_808","historical_fold4","historical_reserved","new_holdout","uncertain"}:
            protected.add(r["md5"])
    for r in table(d/"external/old-crosswalk.tsv"):
        graph.join(r["md5"],"radar/"+r["family"])
        if r["old_role"] not in {"train","select"}:protected.add(r["md5"])
    for r in table(d/"external/charts.tsv"):
        graph.join(r["md5"],"radar/"+r["family"])
        protected.add(r["md5"])
    q=json.loads((private/"passage-blind-20261204/frozen.json").read_bytes())
    review={r["md5"] for r in q["pairs"]}
    assert len(review)==2
    review.update(re.findall(r"md5=([0-9a-f]{32})",(TABLE/"fingerqueue/게이지비교.md").read_text()))
    assert len(review)==8
    protected.update(review)
    blocked={graph.find(k) for k in protected}
    trf={graph.find(k) for k in train}
    sef={graph.find(k) for k in select}
    blocked|=trf&sef
    allowed={k:graph.find(k) for k in base if graph.find(k) not in blocked}
    which={k:("train" if k in train else "select") for k in allowed}
    assert not set(allowed)&protected
    source=private/"radarlearn-20261204/jackruns/sources"
    by=defaultdict(lambda:defaultdict(set))
    for role,f in (("train",source/"train.tsv"),("select",source/"sealed-v3/select.tsv")):
        for r in table(d/role/"labels.tsv"):
            k=r["md5"]
            if k in allowed:
                assert which[k]==role
                by[k][r["evidence"]].add((r["axis"],r["source"]))
        for r in table(f):
            k=r["md5"]
            if k in allowed:
                assert which[k]==role
                by[k]["comment"].add((r["kind"],r["source"]))
    return allowed,which,by,dict(legacy_train=len(train),legacy_select=len(select),excluded_originals=len(review),
               eligible=dict(Counter(which.values())),families={role:len({allowed[k] for k in allowed if which[k]==role})
                                               for role in ("train","select")})


if __name__=="__main__":
    allowed,which,by,summary=panel(Path(sys.argv[1]))
    print(summary)
    for role in ("train","select"):
        counts=Counter()
        for k in allowed:
            if which[k]!=role:continue
            for evidence,labels in by[k].items():
                for tag in {label for label,source in labels}:
                    counts[evidence,tag]+=1
        print(role,sorted(counts.items()))
