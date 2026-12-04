"""평가 레이블 없이 구·확장 원곡 그래프와 보호 차분 포함 범위를 결정한다."""
import csv
from collections import Counter
from pathlib import Path

import numpy as np


def table(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,delimiter="\t"))


class Families:
    def __init__(self):
        self.parent={}

    def find(self,key):
        graph=self.parent
        graph.setdefault(key,key)
        while graph[key]!=key:
            graph[key]=graph[graph[key]]
            key=graph[key]
        return key

    def join(self,a,b):
        x,y=self.find(a),self.find(b)
        if x!=y:
            self.parent[max(x,y)]=min(x,y)


def cohorts(private):
    run=private/"repro/run"
    with np.load(run/"s_inputs.npz",allow_pickle=False) as d:
        md=d["md"].astype(str);old=d["family"];dev=d["dev"].astype(bool)
    split=table(private/"tabletransfer/splits.tsv")
    cross=table(private/"radarlearn-20261204/data/external/old-crosswalk.tsv")
    g=Families()
    for row in split: g.join(row["md5"],"t/"+row["family"])
    for row in cross: g.join(row["md5"],"x/"+row["family"])
    for k,f in zip(md,old,strict=True): g.join(k,"s/"+str(f))
    lookup={r["md5"]:r for r in split}
    fit=np.array([lookup[k]["role"]=="historical_train" and lookup[k]["old_fold"] in ("0","1","2","3") for k in md])
    ids=np.array([g.find(k) for k in md])
    assert sum(fit)==1568 and sum(~dev)==808 and not np.any(fit & ~dev)
    assert all(lookup[k]["historical_set"]=="external808" for k in md[~dev])
    def separate(anchors):
        block=set(ids[anchors])
        return ~dev & np.array([f not in block for f in ids])
    groups=dict(original808=~dev,expanded_no_fit=separate(fit),expanded_no_base_development=separate(dev))
    info={tag:dict(charts=int(mask.sum()),original_families=len(set(old[mask])),
                   expanded_families=len(set(ids[mask])),removed=int((~dev & ~mask).sum()))
          for tag,mask in groups.items()}
    return md,fit,ids,groups,info
