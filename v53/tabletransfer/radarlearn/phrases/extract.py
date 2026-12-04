"""공개 네 표와 옛 원본의 실제 구절 특징을 비공개 SQLite에 이어 기록한다."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess

HERE=Path(__file__).resolve().parent
MOTIONS="distributed new_route rhythm crossing chord_transfer fixed_jack predictable".split()
MOMENTS="peak work carry".split()
FIELDS=[f"{prefix}{m}_{n}" for prefix in ("","shuffle_") for m in MOTIONS for n in MOMENTS]

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def extract(private, out, exe):
    os.umask(0o077)
    src={}
    for folder in (private/"identifiability-sources/external",private/"identifiability-sources/charts",private/"tabletransfer/charts"):
        src.update((p.stem,p) for p in folder.glob("*.bms"))
    with (private/"tabletransfer/native.tsv").open() as f:
        keys=sorted(r["md5"] for r in csv.DictReader(f,delimiter="\t"))
    if set(keys)-src.keys():raise ValueError("원본 누락")
    content={}
    for k in keys:
        b=src[k].read_bytes()
        if hashlib.md5(b).hexdigest()!=k:raise ValueError("원본 MD5 변경")
        content[k]=hashlib.sha256(b).hexdigest()
    provenance=dict(cpp=digest(HERE/"probe.cpp"), formula=digest(HERE/"phrase.hpp"),exe=digest(exe),
                    files=hashlib.sha256(json.dumps(content,sort_keys=True).encode()).hexdigest())
    version=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest()
    with sqlite3.connect(out/(version+".sqlite")) as db:
        db.execute("create table if not exists features (md text primary key, line text not null)")
        done={v for v, in db.execute("select md from features")}
        pending=[k for k in keys if k not in done]
        for i in range(0,len(pending),64):
            part=pending[i:i+64]
            raw=subprocess.run([exe],input="".join(str(src[k])+"\n" for k in part),
                               stdout=subprocess.PIPE,check=True,text=True).stdout.splitlines()
            if [r.split("\t")[0] for r in raw]!=part:raise ValueError("특징 입력/출력 불일치")
            with db:db.executemany("insert into features values (?,?)",zip(part,raw,strict=True))
        with (out/"features.tsv").open("w") as f:
            f.write("\t".join(["md5","rows",*FIELDS])+"\n")
            for l, in db.execute("select line from features order by md"):f.write(l+"\n")
    (out/"feature-source.json").write_text(json.dumps(dict(**provenance,version=version,charts=len(keys),
                                     output=digest(out/"features.tsv")),indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for s in ("private","out","exe"):p.add_argument(s,type=Path)
    extract(**vars(p.parse_args()))
