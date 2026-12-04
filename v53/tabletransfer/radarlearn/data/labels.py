"""공식 MD5가 같은 전문표와 사람의 채보 해설만 역할별로 기록한다."""
import argparse
from collections import Counter,defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

from split import HERE, V53, ROLES, read, sha, write

# '배치가 어렵다'는 명시적 설명과 TECH 주축 판정을 구분한다.
WORDS = {
    "NOTES":r"乱打|コードストリーム",
    "JACK":r"縦連|微縦|連打譜面|ジャック",
    "DELAY":r"ディレイ|ディレ[イィ]",
    "SCRATCH":r"連皿|皿複合|皿絡み|着地",
    "CHORD":r"デニム|コードジャック|同時押し連打",
    "TECH":r"テクニカル|テクニック譜面|運指難|運指力",
    "STAMINA":r"体力|持久力",
    "SOF-LAN":r"ソフラン|速度変化",
}
CONTEXT = {
    "SIMULTANEOUS":r"同時押|ガチ押","ANCHOR":r"軸","POLYRHYTHM":r"ポリリズム",
    "JACK_OR_CHORD":r"ガチ押",
    "TIMING_COMPLEX":r"リズム難|ハネリズム|変拍子|複合リズム",
    "GRIP_COMPLEX":r"押しづらい配置|押しにくい配置|押し難い配置|螺旋階段|縦連絡み",
}
NEG = re.compile(r"[?？]|なし|無し|ない|無い|ではなく|非[ぁ-んァ-ン一-龯]|修正|抜け|ズレ検出|無関係|不明|謎|作者名")
PATTERNS = {key:re.compile(pattern) for key,pattern in (WORDS|CONTEXT).items()}
FOCUS = {key:re.compile("(?:%s)(?:が|を|の)?(?:メイン|主体|中心)|(?:メイン|主体|中心)(?:は|が)(?:%s)"%(pat,pat)) for key,pat in WORDS.items()}
SCOPED = re.compile(r"前半|中盤|後半|終盤|序盤|ラスト|局所|途中|一部")
PRIORITY={"context":0,"mention":1,"positive":2,"primary":3}


def annotations(text):
    out={}
    for token in re.split(r"[、,。/;\n]",unicodedata.normalize("NFKC",text or "")):
        if NEG.search(token):continue
        for axis,pattern in PATTERNS.items():
            if not pattern.search(token):continue
            evidence="context" if axis in CONTEXT else "mention"
            if axis in FOCUS and FOCUS[axis].search(token) and not SCOPED.search(token):evidence="primary"
            if axis not in out or PRIORITY[out[axis]]<PRIORITY[evidence]:out[axis]=evidence
    return out


def add_comments(tags,source,rows):
    for row in rows:
        md=(row.get("md5") or "").lower()
        if not re.fullmatch("[0-9a-f]{32}",md):continue
        for axis,evidence in annotations(row.get("comment") or "").items():
            key=(md,axis,source); old=tags.get(key,"context")
            tags[key]=max((evidence,old),key=PRIORITY.get)


def collect(private,extra=()):
    tags={}
    raw=V53/"recovery/data/v53-primary-membership"
    with gzip.open(raw/"primary.tsv.gz","rt") as f:
        for line in f:
            md,axis,url=line.rstrip().split("\t")
            tags[(md,axis.upper(),url)]="positive"
    with gzip.open(raw/"scramble.tsv.gz","rt") as f:
        for line in f:
            tags[(line.split("\t")[0],"SCRATCH","scramble")]="positive"
    for md in (V53/"field/arm.tsv").read_text().splitlines()[1:]:
        tags[(md,"JACK_OR_CHORD","gachi")]="context"
    files={s:private/"coverage"/(s+".json") for s in ("getaji","mochi")}
    files.update(extra)
    for source,p in files.items():
        add_comments(tags,source,json.loads(p.read_bytes().decode("utf-8-sig")))
    return tags,files


def targets(private):
    values=defaultdict(set)
    for row in json.loads((private/"repro/run/entries.json").read_bytes()):
        if row.get("entryType")!="chart":continue
        hard=(row.get("clearDifficultyStarRatings") or {}).get("hard")
        if hard is not None and math.isfinite(float(hard)):
            values[row["md5"].lower()].add(float(hard))
    return {md:next(iter(v)) for md,v in values.items() if len(v)==1}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("--extra",action="append",default=[],help="출처이름=표JSON")
    args=p.parse_args()
    private=args.private.resolve();base=private/"radarlearn-20261204/data"
    extra={k:Path(v) for k,v in (s.split("=",1) for s in args.extra)}
    tags,files=collect(private,extra.items())
    hard=targets(private)
    summary={}
    for role in ROLES:
        dest=base/role
        ids={r["md5"] for r in read(dest/"charts.tsv")}
        rows=[dict(md5=m,axis=a,source=s,evidence=e) for (m,a,s),e in sorted(tags.items()) if m in ids]
        write(dest/"labels.tsv",["md5","axis","source","evidence"],rows)
        write(dest/"hard.tsv",["md5","hard"],(dict(md5=md,hard=hard[md]) for md in sorted(ids&hard.keys())))
        summary[role]=dict(rows=len(rows),labeled=len({r['md5'] for r in rows}),hard=len(ids&hard.keys()),
                           by_axis=Counter(r["axis"] for r in rows),by_evidence=Counter(r["evidence"] for r in rows),
                           sha256=sha(dest/"labels.tsv"))
    info=dict(roles=summary,sources={s:sha(p) for s,p in files.items()},extractor_sha256=sha(Path(__file__)))
    (base/"labels.json").write_text(json.dumps(info,indent=2)+"\n")
    print(json.dumps({k:(r['rows'],r['labeled'],r['hard']) for k,r in summary.items()}))


if __name__=="__main__":
    main()
