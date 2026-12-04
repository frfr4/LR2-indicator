"""공개 행사 후기 4개, 추가 공개 표와 지정 SP7 원본 7개를 비공개 폴더로 복원한다."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys

from external_notes import EVENTS, SOURCE_URLS, json_rows

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from collect_charts import Viewer

PANEL = (
    ("khibine","Stellar Flare [7key ANOTHER]"),
    ("khibine","F0 CHA0S [INSANE]"),
    ("khibine","Seventeen++ [7keys ANOTHER]"),
    ("khibine","techいも [7K ANOTHER]"),
    ("normal2","うさぎ祭り summer blossom [7K Another: Summer Blossom Bunny Festival]"),
    ("normal2","Mr. BLACKRUM [SP INSANE -Kraken-]"),
    ("normal2","rorschachVIP"),
)


def store(path,data):
    if path.is_file():
        if path.read_bytes()!=data:
            raise ValueError(f"기존 스냅샷과 다릅니다 {path}")
        return
    partial=path.with_suffix(".partial")
    partial.write_bytes(data)
    partial.replace(path)


def page(url,path):
    if path.is_file():return
    data=subprocess.check_output(["curl","--fail","--silent","--show-error","--location",
                                  "--max-time","25","--max-filesize","4000000","-A","Mozilla/5.0",url])
    store(path,data)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    a=p.parse_args()
    os.umask(0o077)
    private=a.private.resolve()
    if private.is_relative_to(HERE.parents[3]):
        p.error("비공개 원본은 저장소 밖에 둡니다")
    base=private/"radarlearn-20261204/data"
    out=base/"external-notes"
    nominated=base/"external/nominated"
    for d in (out,nominated):d.mkdir(mode=0o700,parents=True,exist_ok=True)
    page(SOURCE_URLS["minna"],out/"minna-index.html")
    page(SOURCE_URLS["minna"]+"header.json",out/"minna-header.json")
    page(json.loads((out/"minna-header.json").read_bytes())["data_url"],out/"minna.json")
    for name,ev,num,*_ in EVENTS:
        page(f"https://manbow.nothing.sh/event/event.cgi?action=More_def&event={ev}&num={num}",out/(name+".html"))
    tables={name:json_rows(base/"sources"/(name+".json")) for name,_ in PANEL}
    viewer=Viewer()
    data=io.StringIO()
    fields=("md5","title","artist","url","source")
    w=csv.DictWriter(data,fieldnames=fields,delimiter="\t",lineterminator="\n")
    w.writeheader()
    for name,title in PANEL:
        matches=[r for r in tables[name] if r.get("title")==title]
        if len(matches)!=1:raise ValueError(f"지정 차분 이름과 MD5를 확인하세요 {title}")
        r=matches[0]
        key=r["md5"].lower()
        path=nominated/(key+".bms")
        existing=next((p for p in (path,base/"external/charts"/path.name,private/"tabletransfer/charts"/path.name) if p.exists()),None)
        if existing:
            raw=existing.read_bytes()
        else:
            status,raw=viewer.read(key)
            if raw is None:raise RuntimeError(f"{key}: {status}")
        if hashlib.md5(raw).hexdigest()!=key:raise ValueError("BMS 바이트의 MD5가 일치하지 않습니다")
        store(path,raw)
        w.writerow(dict(md5=key,title=r["title"],artist=r["artist"],url=r["url"],source=name))
    store(nominated.parent/"nominated.tsv",data.getvalue().encode())


if __name__=="__main__":
    main()
