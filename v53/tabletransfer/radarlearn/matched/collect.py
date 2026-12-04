"""공통 train 원곡 목록의 원본만 읽어 시간순 후보를 비공개로 저장한다."""
import argparse
import csv
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def boundary(data):
    t=data/"train/charts.tsv"
    with t.open() as f:train=list(csv.DictReader(f,delimiter="\t"))
    if not all(r["role"]=="train" and r["blind30_family"]==r["legacy_family"]=="0" for r in train):
        raise ValueError("훈련 전용 원곡이 아님")
    with (data/"external/old-crosswalk.tsv").open() as f:walk=list(csv.DictReader(f,delimiter="\t"))
    with (data/"external/charts.tsv").open() as f:external={r["family"] for r in csv.DictReader(f,delimiter="\t")}
    roots={r["md5"]:r["family"] for r in walk}
    roles=defaultdict(set)
    for r in walk:roles[r["family"]].add(r["old_role"])
    keep={}
    for r in train:
        family=roots[r["md5"]]
        if roles[family]=={"train"} and family not in external:
            keep[r["md5"]]=dict(r,family=family)
    return keep,dict(original_charts=len(train),original_families=len({r["family"] for r in train}),
                     training_charts_after_crosswalk=len(keep),training_families_after_crosswalk=len({r["family"] for r in keep.values()}),
                     hashes={str(q.relative_to(data)):digest(q) for q in (t,data/"external/old-crosswalk.tsv",data/"external/charts.tsv")})

def collect(private,out,exe):
    os.umask(0o077)
    data=private/"radarlearn-20261204/data"
    eligible,border=boundary(data)
    train=list(eligible.values())
    folders=[private/p for p in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external")]
    paths=[];hashes={}
    for r in train:
        md=r["md5"];p=next((d/(md+".bms") for d in folders if (d/(md+".bms")).is_file()),None)
        if p is None:raise ValueError("MD5 원본 누락")
        raw=p.read_bytes()
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError("원본 해시 오류")
        paths.append(p);hashes[md]=hashlib.sha256(raw).hexdigest()
    out.mkdir(parents=True,exist_ok=True)
    schema=dict(boundary=border,source=digest(Path(__file__).with_name("extract.cpp")),exe=digest(exe),
                catalog=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest())
    info=out/"source.json"
    if info.is_file():
        old=json.loads(info.read_bytes())
        if old["version"]==schema and (out/"candidates.tsv").is_file() and digest(out/"candidates.tsv")==old["tsv_sha256"]:
            return
    with tempfile.NamedTemporaryFile(dir=out,delete=False) as temp:
        subprocess.run([exe],input="".join(str(p)+"\n" for p in paths).encode(),stdout=temp,check=True)
    os.replace(temp.name,out/"candidates.tsv")
    maps=subprocess.run([exe,"--maps"],stdout=subprocess.PIPE,check=True).stdout
    (out/"maps.tsv").write_bytes(maps)
    info.write_text(json.dumps(dict(version=schema,charts=len(train),families=len({r["family"] for r in train}),
                    tsv_sha256=digest(out/"candidates.tsv"),maps_sha256=hashlib.sha256(maps).hexdigest()),indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("private","out","exe"):p.add_argument(name,type=Path)
    collect(**vars(p.parse_args()))
