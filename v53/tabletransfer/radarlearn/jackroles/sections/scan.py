"""엄격 훈련 원곡의 공개 해설·원본 제작자 주석만 읽어 마디 지정 후보 문장을 보존한다."""
import argparse
from collections import Counter, defaultdict
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/"jackruns/sources"))
from build import VERIFIED, groups
from fetch import ARTICLE_SHA, WANTED

BAR = re.compile(r"小節|小节|마디|(?<![a-z])(?:measures?|bars?)(?![a-z])|(?<![a-z])m\.?\s*[0-9]{1,3}\b|(?<![0-9a-z])#\s*[0-9]{2,3}(?![0-9a-z:])", re.I)
ROLE = re.compile(r"縦.?連|縦押|連打|同時押|同時打|和音|微縦|[23二三](?:連|打)|ジャック|"
                  r"アンカー|軸(?:押|鍵|打)|片手トリル|chord.?jack|jack|anchor|연타|트릴|화음",re.I)
NUMBER = re.compile(r"[0-9一二三四五六七八九十百]")
FIELDS = ("comment","tag","memo")
SOURCE = ("getaji","mochi","normal2","khibine","gachi","vertical","minijack","renda2")


def normal(s):
    return unicodedata.normalize("NFKC",html.unescape(str(s)))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def texts(parts):
    return [normal(s).strip() for s in parts if isinstance(s,str) and s.strip()]


def chart_path(private,md):
    for folder in ("tabletransfer/charts","identifiability-sources/charts","identifiability-sources/external"):
        f=private/folder/(md+".bms")
        if f.is_file():
            return f
    raise FileNotFoundError(md)


def chart_comments(path,md):
    raw=path.read_bytes()
    if hashlib.md5(raw).hexdigest()!=md:
        raise ValueError("훈련 원본 해시 불일치")
    for enc in ("utf-8-sig","cp932","cp949","latin1"):
        try:
            decoded=raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    kept=[]
    for line in decoded.splitlines():
        if not re.match(r"^\s*(?:#(?:COMMENT|SUBCOMMENT)\b|//|;|/\*|\*)",line,re.I):
            continue
        if re.fullmatch(r"\s*\*[-\s]*(?:MAIN DATA|HEADER|EXPANSION|DEFINITION|COMMENT) FIELD\s*",line,re.I):
            continue
        if re.fullmatch(r"\s*;\s*(?:Header|Part \d+|Created by GDA Creator.*)\s*",line,re.I):
            continue
        if re.fullmatch(r'\s*#(?:SUB)?COMMENT\s*["\s]*',line,re.I):
            continue
        kept.append(line.strip())
    return kept


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private",type=Path)
    args=cli.parse_args()
    os.umask(0o077)
    p=args.private.resolve()
    corpus=p/"radarlearn-20261204"
    ids=groups(corpus/"data")["train"]
    out=p/"jackroles-sections-20261204"
    out.mkdir(mode=0o700,exist_ok=True)
    root=corpus/"jackruns/sources/snapshots"
    sources={name:p/"coverage"/(name+".json") for name in SOURCE[:2]}
    sources.update({name:corpus/"data/sources"/(name+".json") for name in SOURCE[2:5]})
    sources.update({name:root/(name+".json") for name in SOURCE[5:]})
    seen=defaultdict(set)
    charts_with_text=defaultdict(set)
    candidates=[]
    movement=defaultdict(set)
    field_counts=Counter()
    hashes={}
    def inspect(md, source, field, line):
        seen[source].add(md)
        if not line:
            return
        charts_with_text[source].add(md)
        field_counts[source,field]+=1
        for sentence in filter(None,re.split(r"[。！？!?\r\n]+",line)):
            if ROLE.search(sentence):
                movement[source].add(md)
            if BAR.search(sentence):
                candidates.append(dict(source=source,md5=md,family=ids[md],field=field,text=sentence,
                                       numerical=bool(NUMBER.search(sentence)),movement=bool(ROLE.search(sentence))))
    for name,source in sources.items():
        raw=source.read_bytes()
        hashes[name]=digest(raw)
        if hashes[name]!=WANTED[name]:
            raise ValueError("고정 전문표 내용 변경: "+name)
        for r in json.loads(raw.decode("utf-8-sig")):
            md=(r.get("md5") or "").lower()
            if md not in ids:
                continue
            seen[name].add(md)
            for field in FIELDS:
                for line in texts([r.get(field)]):
                    inspect(md,name,field,line)
    for md in sorted(ids):
        seen["bms_comments"].add(md)
        for line in texts(chart_comments(chart_path(p,md),md)):
            inspect(md,"bms_comments","author",line)
    # 기존 추가 연구에서 공식 표 ID까지 검산한 노렌 글의 정확한 해당 곡 절만 본다.
    exact=json.loads((corpus/"jackruns/sources/source-cases.json").read_text())
    target,= [r["md5"] for r in exact if r["source"]=="noren"]
    if target not in ids:
        raise ValueError("글의 확정 차분이 엄격 훈련군 밖")
    note=json.loads((root/"noren-note.json").read_bytes())["data"]["body"]
    if digest(note.encode())!=ARTICLE_SHA:
        raise ValueError("글의 원문 변경")
    prose=normal(re.sub("<[^>]+>"," ",note))
    joined=re.sub(r"\s+","",prose)
    section=joined.split("★10ラス・リグ(---)",1)[1].split("★11",1)[0]
    inspect(target,"noren","article",section)
    hashes["noren"]=ARTICLE_SHA
    (out/"candidates.json").write_text(json.dumps(candidates,ensure_ascii=False,indent=2)+"\n")
    summary={}
    for name in [*SOURCE,"noren","bms_comments"]:
        c=[r for r in candidates if r["source"]==name]
        summary[name]=dict(matched_charts=len(seen[name]),text_charts=len(charts_with_text[name]),
                           broadly_mentions_motion=len(movement[name]),bar_candidates=len(c),
                           charts_with_bar_candidates=len({r["md5"] for r in c}),
                           candidate_with_motion=sum(r["movement"] for r in c))
    report=dict(train_charts=len(ids),train_families=len(set(ids.values())),snapshots=hashes,
                sources=summary,charts_in_any_table=len(set.union(*(seen[n] for n in SOURCE))),
                charts_with_table_text=len(set.union(*(charts_with_text[n] for n in SOURCE))),
                candidate_sha256=digest((out/"candidates.json").read_bytes()))
    (out/"scan.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":
    main()
