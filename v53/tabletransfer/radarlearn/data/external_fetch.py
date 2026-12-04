"""현재 카탈로그 밖 해설·전문표 차분을 고정 시드로 추출해 SP7 BMS 원본을 확인한다."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import re
import sys
from labels import annotations
from split import HERE,read,sha

sys.path.insert(0,str(HERE.parents[1]))
from collect_charts import Viewer
from families import titles,GENERIC
sys.path.insert(0,str(HERE.parents[1]/"native"))
from native.audit import active,P2,KEY67


def sources(p):
    return {**{n:p/"coverage"/(n+".json") for n in ("getaji","mochi")},
            **{n:p/"radarlearn-20261204/data/sources"/(n+".json") for n in ("khibine","normal2","gachi")}}


def choose(private,limit):
    known={r["md5"] for r in read(private/"tabletransfer/splits.tsv")}
    groups=defaultdict(list); details=defaultdict(list)
    for source,file in sources(private).items():
        for r in json.loads(file.read_bytes().decode("utf-8-sig")):
            md=(r.get("md5") or "").lower()
            if not re.fullmatch("[0-9a-f]{32}",md) or md in known:continue
            text="、".join(str(r.get(k) or "") for k in ("comment","tag"))
            axes=set(annotations(text))
            if source=="gachi":axes.add("JACK_OR_CHORD")
            for a in axes:groups[source,a].append(md)
            details[md].append((source,r))
    for key,members in groups.items():
        groups[key]=sorted(set(members),key=lambda md:hashlib.sha256(("radarlearn-external-v1/"+md).encode()).digest())
    seen=set(); used=set(); chosen=[]
    for layer in itertools.zip_longest(*(groups[k] for k in sorted(groups))):
        for md in layer:
            if md is None or md in seen:continue
            seen.add(md)
            tokens=set()
            for source,row in details[md]:
                tokens.update(titles(row.get("title",""))-GENERIC)
            if not tokens or min(map(len,tokens))<3 or tokens&used:continue
            chosen.append(md);used.update(tokens)
            if len(chosen)==limit:return chosen,details
    return chosen,details


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('private',type=Path);ap.add_argument('--limit',type=int,default=768)
    args=ap.parse_args();private=args.private.resolve();out=private/'radarlearn-20261204/data/external'
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    charts=out/'charts';charts.mkdir(mode=0o700,exist_ok=True)
    order,details=choose(private,args.limit)
    manifest=out/'candidate-md5s.txt';s=''.join(m+'\n' for m in order)
    if manifest.is_file() and manifest.read_text()!=s:raise ValueError("고정 추출 목록 불일치")
    manifest.write_text(s)
    log=out/'retrieval.jsonl'
    prior={r['md5']:r for r in map(json.loads,log.read_text().splitlines())} if log.is_file() else {}
    remaining=[m for m in order if m not in prior or (prior[m]['status']=='ok' and not (charts/(m+'.bms')).is_file())]
    viewer=Viewer()
    def get(md):
        status,raw=viewer.read(md);row=dict(md5=md,status=status)
        if raw is not None:
            actual=hashlib.sha256(raw).hexdigest()
            expected={str(r.get('sha256','')).lower() for _,r in details[md] if re.fullmatch('[a-fA-F0-9]{64}',str(r.get('sha256','')))}
            if expected and expected!={actual}:row['status']='table_sha_mismatch'
            elif active(P2,raw) or not active(KEY67,raw) or re.search(rb'(?mi)^#PLAYER[ \t]+[234]',raw):row['status']='unconfirmed_SP7'
            else:
                (charts/(md+'.bms')).write_bytes(raw)
                row.update(bytes=len(raw),sha256=actual,status='ok')
        return row
    with log.open('a') as outlog,ThreadPoolExecutor(max_workers=4) as pool:
        for i,row in enumerate(pool.map(get,remaining),1):
            prior[row['md5']]=row
            outlog.write(json.dumps(row)+'\n');outlog.flush()
            if i%100==0:print(i,len(remaining),Counter(r['status'] for r in prior.values()),flush=True)
    print(Counter(r['status'] for r in prior.values()))


if __name__=='__main__':main()
