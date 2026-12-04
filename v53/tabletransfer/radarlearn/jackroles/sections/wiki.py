"""기존 위키의 등급 색인과 엄격 train 제목을 먼저 대조하고 실제 링크 MD5가 맞는 곡만 읽는다."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
import argparse
import csv
import hashlib
import html
import json
from pathlib import Path
import re
import sys
import urllib.request
from scan import HERE, groups, normal, BAR, ROLE, digest, WANTED, ARTICLE_SHA, NUMBER
import os

BASE="https://w.atwiki.jp/bms_progress/pages/"
LINK=re.compile(r'<a\b[^>]*?href=["\x27]([^"\x27]+)["\x27][^>]*>(.*?)</a>',re.I|re.S)
RAWBAR=re.compile(r'(?:小節|小节|마디)|(?:measure|bar)\b|#\s*[0-9]{2,3}\b',re.I)
TAG=re.compile(r'<[^>]+>')
def plain(s):
    return normal(TAG.sub('',s)).strip()
def key(s):
    return re.sub(r'\s+','',plain(s)).casefold()
def body(s):
    return s.split('id="wikibody"',1)[1].split('<!--@@@@@-->',2)[1]
def file_page(directory, name, pid):
    path=directory/(name+'-'+str(pid)+'.html')
    if not path.exists():
        req=urllib.request.Request(BASE+str(pid)+'.html',headers={'User-Agent':'OpenLR2 chart passage source audit'})
        with urllib.request.urlopen(req,timeout=22) as f:
            raw=f.read()
        tmp=path.with_suffix('.tmp')
        tmp.write_bytes(raw)
        tmp.replace(path)
    return path.read_bytes()
def clipped(line):
    for s in re.split(r'[。！？!?\r\n]+',line):
        if BAR.search(s):
            yield (s,bool(ROLE.search(s)))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    args=ap.parse_args()
    os.umask(0o077)
    p=args.private.resolve()
    out=p/"jackroles-sections-20261204"
    folder=out/"wiki"
    folder.mkdir(parents=True,exist_ok=True)
    corp=p/"radarlearn-20261204"
    ids=groups(corp/"data")["train"]
    snap=corp/"jackruns/sources/snapshots"
    official=json.loads((p/"tabletransfer/tables/insane.json").read_bytes())
    by=defaultdict(set)
    for r in official:
        by[str(r["level"]),key(r["title"])].add(r["md5"].lower())
    train={k:next(iter(v)) for k,v in by.items() if len(v)==1 and next(iter(v)) in ids}
    foot=(snap/"maia.html").read_text()
    index={}
    for link,title in LINK.findall(foot):
        level=re.fullmatch(r'★(\d+)',plain(title))
        page=re.fullmatch(r'(?:https?:)?//w.atwiki.jp/bms_progress/pages/(\d+)\.html',link)
        if page and level:index[level[1]]=int(page[1])
    pending=[(lv,page) for lv,page in index.items() if any(k[0]==lv for k in train)]
    by_chart={}
    index_hash={}
    def get_index(pair):
        lv,pid=pair
        blob=file_page(folder,"index",pid)
        return lv,blob
    with ThreadPoolExecutor(3) as pool:
        for level,raw in pool.map(get_index,pending):
            index_hash[level]=digest(raw)
            for link,title in LINK.findall(body(raw.decode())):
                page=re.fullmatch(r'(?:https?:)?//w.atwiki.jp/bms_progress/pages/(\d+)\.html',link)
                md=train.get((level,key(title)))
                if page and md:
                    if md in by_chart and by_chart[md]!=int(page[1]):
                        raise ValueError("곡 링크 중복")
                    by_chart[md]=int(page[1])
    with (corp/"jackruns/sources/train.tsv").open() as f:
        prior={r['md5'] for r in csv.DictReader(f,delimiter='\t') if
               r['kind'] in ('short_explicit','simultaneous_unsized','vertical_unsized','vertical_table_unsized')}
    order=sorted(by_chart,key=lambda md:(md not in prior,hashlib.sha256(('jackroles-sections-v1/'+md).encode()).digest()))
    plan=[(md,by_chart[md]) for md in order[:64]]
    contents=json.dumps(plan,indent=2)+'\n'
    frozen=out/'wiki-plan.json'
    if frozen.exists() and contents!=frozen.read_text():raise ValueError('위키 계획 변경')
    frozen.write_text(contents)
    paragraphs=[]
    count=Counter()
    source_hash={}
    def doc(pair):
        md,pid=pair
        blob=file_page(folder,"chart",pid)
        return md,pid,blob
    with ThreadPoolExecutor(3) as pool:
        for md,pid,raw in pool.map(doc,plan):
            source_hash[str(pid)]=digest(raw)
            markup=body(raw.decode())
            chart_links=set(re.findall(r'[?&](?:bms)?md5=([a-f0-9]{32})\b',html.unescape(markup),re.I))
            if chart_links!={md}:
                count["ambiguous_or_unverified_md5"]+=1
                continue
            count["wiki_exact_md5"]+=1
            # URL·통계 테이블을 제거하고 설명 목록의 항목과 설명문을 읽는다.
            m=re.sub(r'<table\b.*?</table>|<form\b.*?</form>|<a\b[^>]+>https?[^<]*</a>',' ',markup,flags=re.S|re.I)
            m=re.sub(r'<!--.*?-->','',m,flags=re.S)
            parts=re.split(r'</(?:li|p|div|h[1-6])\s*>|<br\b[^>]*>',m,flags=re.I)
            for seg in parts:
                tx=plain(seg)
                for sentence,move in clipped(tx):
                    paragraphs.append(dict(source="wiki",page=pid,md5=md,text=sentence,movement=move))
    note=json.loads((snap/"noren-note.json").read_bytes())["data"]["body"]
    if digest(note.encode())!=ARTICLE_SHA:raise ValueError("글 지문 변경")
    level=None
    matched=set()
    for tag,segment in re.findall(r'<(h2|p)\b[^>]*>(.*?)</\1\s*>',note,re.I|re.S):
        if tag.lower()=='h2':
            hit=re.fullmatch(r'★(\d+)',plain(segment))
            level=hit[1] if hit else None
            continue
        title,*detail=re.split(r'<br\b[^>]*>',segment,flags=re.I)
        md=train.get((level,key(title)))
        if md is None or not detail:
            continue
        matched.add(md)
        for line in detail:
            for sentence,move in clipped(plain(line)):
                paragraphs.append(dict(source="noren",page="n9cc24c5aabd3",md5=md,text=sentence,movement=move))
    (out/'wiki-candidates.json').write_text(json.dumps(paragraphs,ensure_ascii=False,indent=2)+'\n')
    manifest=dict(wiki_index=data_info(index_hash),wiki_charts=data_info(source_hash),eligible_insane_charts=len(set(train.values())),
                  matched_index=len(by_chart),retrieved=len(plan),**dict(count),noren_exact_level_full_title=len(matched),
                  bar_candidates=dict(Counter(r['source'] for r in paragraphs)),
                  also_mentions_motion=dict(Counter(r['source'] for r in paragraphs if r['movement'])),
                  index_hashes=index_hash,chart_page_hashes=source_hash,
                  plan_sha256=digest(frozen.read_bytes()),candidates_sha256=digest((out/'wiki-candidates.json').read_bytes()))
    (out/'wiki.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if 'hashes' not in k}))
def data_info(d):
    return len(d)
if __name__=='__main__':
    main()
