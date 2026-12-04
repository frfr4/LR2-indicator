"""공식 색인/헤더가 가리키는 두 전문표의 2026-12-04 비공개 스냅샷을 복구한다."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request,urlopen

from build import VERIFIED

PAGES={"minijack":"https://lets-go-time-hell.github.io/mini-jack/",
       "vertical":"https://verticalsub.web.fc2.com/table.html",
       "renda2":"https://renda.konjiki.jp/"}
WANTED=VERIFIED|{"renda2":"111663f81efcd5e957d2182ff5581fec07c0f7e8285b3a6ac662caa6514a4942"}
ARTICLE_SHA="95ea6b0a87d8627fede6a95b4914348a4b3c47225cf656fdc9a25d88fcb45368"


class Table(HTMLParser):
    header=""
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="meta" and a.get("name","").lower()=="bmstable":self.header=a["content"]


def get(url):
    req=Request(url,headers={"User-Agent":"OpenLR2 public chart pattern attribution"})
    with urlopen(req,timeout=30) as response:return response.read()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("private",type=Path)
    args=parser.parse_args()
    out=args.private.resolve()/"radarlearn-20261204/jackruns/sources/snapshots"
    out.mkdir(parents=True,mode=0o700,exist_ok=True)
    for name,url in PAGES.items():
        path=out/(name+".json")
        if path.is_file():body=path.read_bytes()
        else:
            page=get(url);markup=Table();markup.feed(page.decode("utf-8",errors="replace"))
            if not markup.header:raise ValueError("공식 헤더 누락")
            header_url=urljoin(url,markup.header)
            head=get(header_url)
            body=get(urljoin(header_url,json.loads(head.decode("utf-8-sig"))["data_url"]))
            if hashlib.sha256(body).hexdigest()==WANTED[name]:
                (out/(name+".html")).write_bytes(page);(out/(name+"-header.json")).write_bytes(head)
        if hashlib.sha256(body).hexdigest()!=WANTED[name]:
            raise ValueError(f"공식 표 {name}이 교체되었습니다. 당시 비공개 백업을 복원하세요")
        if not path.exists():
            with path.open("xb") as f:f.write(body)
        print(name,len(json.loads(body.decode("utf-8-sig"))))
    note=out/"noren-note.json"
    data=note.read_bytes() if note.is_file() else get("https://note.com/api/v3/notes/n9cc24c5aabd3")
    text=json.loads(data)["data"]["body"]
    if hashlib.sha256(text.encode()).hexdigest()!=ARTICLE_SHA:raise ValueError("발행된 글의 본문이 바뀌었습니다")
    if not note.exists():note.write_bytes(data)


if __name__=="__main__":
    os.umask(0o077)
    main()
