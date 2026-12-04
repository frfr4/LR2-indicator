"""공개 표의 원본 복구 후 제목·작곡가·키음 파일명 근거로 사전 원곡군을 감사한다."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import io
from itertools import combinations
import json
from pathlib import Path
import re
import unicodedata

from families import GENERIC, TITLE_LINE, atomic_new, sha, titles

ARTIST_LINE=re.compile(rb"^#ARTIST[ \t]+(.*?)[ \t\r]*$",re.M|re.I)
WAV_LINE=re.compile(rb"^#WAV[0-9A-Z]{2}[ \t]+([^\r\n]+)",re.I|re.M)


def words(raw,pattern):
    out=[]
    for value in pattern.findall(raw):
        for enc in ("utf-8","cp932"):
            try:
                out.append(unicodedata.normalize("NFKC",value.decode(enc)).casefold())
                break
            except UnicodeDecodeError:
                continue
    return out


def artist_key(s):
    first=re.split(r"\s*/\s*|\b(?:obj(?:ect)?|bga|movie|visuali[sz]er|譜面)\b",s,maxsplit=1)[0]
    return "".join(c for c in first if c.isalnum())


def wave_signature(raw):
    chunks={s.strip().replace(b"\\",b"/").lower() for s in WAV_LINE.findall(raw)}
    rich={s for s in chunks if re.search(rb"[a-z\x80-\xff]{3}",re.sub(rb"\.[^./]+$",b"",s))}
    if len(chunks)<24 or len(rich)<8:
        return None,0
    return hashlib.sha256(b"\0".join(sorted(chunks))).digest(),len(chunks)


def related(a,b):
    # 제목 본문이 접두·접미 표기까지 연속으로 포함되거나, 일본어 표제 뒤 바로 '-'가 온다.
    for x in a:
        for y in b:
            if x==y and len(x)>=2:return True
            short,long=sorted((x,y),key=len)
            if len(short)>=4 and short in long and len(short)/len(long)>=.4:return True
    return False


def inspect(root,complete):
    with (root/"family-metadata-v1/splits.tsv").open() as f:
        split={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    older=root.parent/"identifiability-sources"
    paths={}
    target={r["md5"].lower() for table in ("satellite","stella","insane","overjoy")
            for r in json.loads((root/"tables"/(table+".json")).read_bytes()) if r.get("md5")}
    for folders in [(older/"charts",older/"external"),(root.parent/"coverage",),(root/"charts",)]:
        for folder in folders:
            for p in folder.glob("*.bms"):
                paths.setdefault(p.stem,p)
    expected=target|{k for k,r in split.items() if r["historical_set"] in ("dev","external808","prior_coverage")}
    if complete and expected!=paths.keys():
        raise ValueError(f"원본 합집합 누락 {len(expected-paths.keys())}, 초과 {len(paths.keys()-expected)}")
    artist={};base={};bucket=defaultdict(list);title_index=defaultdict(set);counts={}
    for k,p in sorted(paths.items()):
        raw=p.read_bytes()
        if hashlib.md5(raw).hexdigest()!=k:raise ValueError("MD5 불일치")
        ts=words(raw,TITLE_LINE)
        tok=set()
        for t in ts:
            tok.update(titles(t)-GENERIC)
            for part in re.split(r"[-～|]",t,maxsplit=1)[:1]:
                v="".join(c for c in part if c.isalnum())
                if len(v)>=2:tok.add(v)
        artist[k]={v for s in words(raw,ARTIST_LINE) if len(v:=artist_key(s))>=2}
        base[k]=tok
        for word in tok:
            if len(word)>=3:
                for composer in artist[k]:title_index[(word,composer)].add(k)
        sound,n=wave_signature(raw)
        if sound:
            bucket[sound].append(k);counts[sound]=n
    links=defaultdict(set); unclear=set(); examined=set(); sizes=Counter()
    def cross(a,b):
        return split[a]["family"]!=split[b]["family"]
    for nums in title_index.values():
        for a,b in combinations(sorted(nums),2):
            if cross(a,b):
                links[(a,b)].add("title_artist")
    for sig,nums in bucket.items():
        for a,b in combinations(sorted(nums),2):
            if not cross(a,b):continue
            pair=(a,b);examined.add(pair)
            common=artist[a]&artist[b]
            if common and related(base[a],base[b]):
                links[pair].add("wav_artist_title");sizes[counts[sig]]+=1
            else:unclear.add(pair)
    unclear-=links.keys()
    # 키음 목록만 같은 별개 원곡을 병합하지 않는다. 충돌하는 훈련/평가 경계에서는 불명 차분을 격리한다.
    quarantine=set()
    weak_cross=Counter()
    for a,b in unclear:
        ra,rb=split[a],split[b]
        if ra["role"]!=rb["role"]:
            weak_cross["/".join(sorted((ra["role"],rb["role"])))]+=1
        # 같은 historical_train 내부에서도 곡군 교차검증 분할이 다를 수 있다.
        for k in (a,b):
            if split[k]["role"] in ("new_train","new_holdout","historical_train"):quarantine.add(k)
    rows=io.StringIO();w=csv.writer(rows,delimiter="\t",lineterminator="\n")
    w.writerow(["md5","other","action","evidence"])
    for (a,b),why in sorted(links.items()):w.writerow([a,b,"merge","+".join(sorted(why))])
    for k in sorted(quarantine):w.writerow([k,"","quarantine","shared_wav_across_role_unresolved"])
    raw=rows.getvalue().encode()
    summary=dict(source_charts=len(paths),expected_charts=len(expected),all_present=expected==paths.keys(),
        new_charts_checked=sum(split[k]["role"] in ("new_train","new_holdout") for k in paths),
        seed_split_sha256=sha(root/"family-metadata-v1/splits.tsv"),
        links_sha256=hashlib.sha256(raw).hexdigest(),meta_independent_cross_pairs=len(links),
        cross_pairs_with_identical_distinctive_wav_lists=len(examined),wav_only_pairs=len(unclear),
        confirmed_pair_reasons=dict(Counter("+".join(sorted(v)) for v in links.values())),
        unresolved_crossrole=dict(weak_cross),quarantined_charts=len(quarantine))
    return raw,summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("root",type=Path);p.add_argument("--final",action="store_true")
    a=p.parse_args()
    raw,summary=inspect(a.root,a.final)
    if a.final:
        atomic_new(a.root/"family-source-links.tsv",raw)
        atomic_new(a.root/"family-source-aggregate.json",(json.dumps(summary,indent=2,sort_keys=True)+"\n").encode())
    print(json.dumps(summary,indent=2,sort_keys=True))
