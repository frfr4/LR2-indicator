"""등급·기록·예측을 읽지 않고 옛 카탈로그와 공개 표 차분의 원곡군을 고정한다."""
import argparse
from collections import Counter, defaultdict
import csv
from difflib import SequenceMatcher
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib.parse import parse_qsl, unquote, urlsplit

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "research"))
import cohort

SEED = "OpenLR2/tabletransfer/independent-v1/"
MD5 = re.compile(r"[0-9a-f]{32}")
SHA = re.compile(r"[0-9a-f]{64}")
GENERIC = {"untitled", "unknown", "noname", "nontitle", "title", "タイトル未定", "無題"}
GENERIC |= {"another", "normal", "insane", "hard", "hyper", "beginner", "lunatic", "easy"}
TITLE_LINE = re.compile(rb"^#TITLE[ \t]+(.*?)[ \t\r]*$",re.M|re.I)
FIELDS = ("md5", "family", "role", "old_fold", "historical_set", "novelty", "blocked_folds", "chart_alias")
TARGETS = ("satellite", "stella")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def atomic_new(path, content):
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError(f"기존에 동결된 파일과 다릅니다. 새 출력 폴더가 필요합니다: {path}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp=Path(f.name)
        f.write(content)
    try:
        os.link(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


class Groups:
    def __init__(self):
        self.parent = {}

    def root(self, key):
        self.parent.setdefault(key, key)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def link(self, first, second):
        a,b=sorted((self.root(first),self.root(second)))
        self.parent[b]=a


def titles(value):
    # 옛 title_keys와 호환하며, 다른 분할로 누출될 수 있는 흔한 접미 표기도 연결한다.
    value = unicodedata.normalize("NFKC", value or "").strip().casefold()
    if not value:
        return set()
    raw = cohort.title_keys(value)
    variants = set()
    for part in {value, *raw}:
        prefix = re.split(r"[\[【〔〈(「『]|\s+[-～~–—]|\s+(?:normal|beginner|hyper|another|insane|lunatic|hard|ex[- ]?hard|bms edit)\b",part)[0]
        for token in (part,prefix):
            token = "".join(c for c in token if c.isalnum())
            if token:
                variants.add(token)
    return variants


def source_url(url):
    """원곡의 단일 배포 파일·곡별 출품 페이지·공유파일 ID만 허용한다."""
    try:
        parsed = urlsplit(url or "")
    except ValueError:
        return None
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path = unquote(parsed.path).rstrip("/")
    query = dict(parse_qsl(parsed.query))
    if not host or parsed.scheme not in ("https","http"):
        return None
    if host == "manbow.nothing.sh" and path.endswith("event.cgi") and all(k in query for k in ("event","num")):
        return "manbow:"+query["event"]+"/"+query["num"]
    if host in ("drive.google.com","docs.google.com"):
        m = re.search(r"/file/d/([^/]+)",path)
        key = m.group(1) if m else query.get("id")
        return "drive:"+key if key else None
    if host in ("mega.nz","mega.co.nz") and (path.startswith("/file/") or parsed.fragment.startswith("!")):
        return "mega:"+(path.split("/")[2] if path.startswith("/file/") else parsed.fragment.split("!")[1])
    if re.search(r"\.(?:rar|zip|7z|bms|bme|bml)$",path,re.I):
        return host+path
    if host.endswith("bmssearch.net") and re.fullmatch(r"/bms/[0-9a-zA-Z_-]+",path):
        return host+path
    return None


def hashes(value):
    if isinstance(value,list):
        return {x.lower() for x in value if isinstance(x,str) and MD5.fullmatch(x.lower())}
    if isinstance(value,str):
        return {x for x in re.split(r"[,;\s]+",value.lower()) if MD5.fullmatch(x)}
    return set()


def known(prepared):
    # 이 입력에서 사용하는 열은 MD5, 기존 원곡군, 분할뿐이다.
    original=cohort.keyed(cohort.lines("original-titles.tsv"))
    legacy=cohort.archive_rows("personal-titles.tsv")
    ref={r["md5"]:{"group":r["group"]} for r in csv.DictReader(
        cohort.lines("radar-v53-source/v52/validation.tsv"),delimiter="\t")}
    keys=sorted(original)
    family,split=cohort.families(keys,original,ref)
    catalog={k:(str(f),str(s)) for k,f,s in zip(keys,family,split)}
    with np.load(prepared/"s_inputs.npz",allow_pickle=False) as d:
        hist={str(k):(str(f),bool(dev),int(fold),str(s)) for k,f,dev,fold,s in
              zip(d["md"],d["family"],d["dev"],d["fold"],d["split"],strict=True)}
    if len(catalog)!=6238 or len(hist)!=2835 or sum(v[1] for v in hist.values())!=2027:
        raise ValueError("기존 개발 또는 평가 분할 불일치")
    if any(catalog[k]!=(f,s) for k,(f,_,_,s) in hist.items()):
        raise ValueError("복원된 옛 원곡군·분할 불일치")
    return catalog,hist,{k:[original[k][0],legacy.get(k,[""])[0]] for k in keys}


def near_candidates(words):
    # 3글자 색인에서 유사 제목 후보를 만든다. 근접 매칭은 계보 증명이 아니라 격리용이다.
    index=defaultdict(list)
    for word in sorted(words):
        if len(word)<5:
            continue
        grams={word[i:i+3] for i in range(len(word)-2)}
        neighbors=Counter(other for g in grams for other in index[g])
        for other,n in neighbors.items():
            if n<2 or abs(len(word)-len(other))>max(6,max(len(word),len(other))*.28):
                continue
            short,long=sorted((word,other),key=len)
            if (len(short)>=6 and long.startswith(short) and len(short)/len(long)>=.73) or (
                    len(short)>=5 and SequenceMatcher(None,word,other,autojunk=False).ratio()>=.90):
                yield word,other
        for g in grams:
            index[g].append(word)


def raw_title_aliases(root,hist):
    records = {}
    for k,(_,dev,_,_) in hist.items():
        folder = "charts" if dev else "external"
        raw = (root/folder/(k+".bms")).read_bytes()
        if hashlib.md5(raw).hexdigest() != k:
            raise ValueError("원본 MD5 불일치: "+k)
        found=set()
        for line in TITLE_LINE.findall(raw):
            for encoding in ("utf-8", "cp932"):
                try:
                    found.update(titles(line.decode(encoding)))
                    break
                except UnicodeDecodeError:
                    continue
        records[k]=found
    return records


def build(prepared,tables,coverage,raw_links=None):
    catalog,hist,oldtitles=known(prepared)
    groups=Groups(); same_chart=Groups()
    names=defaultdict(set); rows=set(catalog)
    token_owner={}; source_owner={}; sha_owner={}
    member=defaultdict(set); tiers=Counter(); qualified=defaultdict(bool)
    for k,(family,_) in catalog.items():
        groups.link(k,family)
        for title in oldtitles[k]:
            names[k].update(titles(title))
    raw_root=coverage.parent.parent/"identifiability-sources"
    for k,aliases in raw_title_aliases(raw_root,hist).items():
        names[k].update(aliases)
    seen_before=set()
    for r in json.loads(coverage.read_bytes())["charts"]:
        k=r["md5"]
        groups.root(k);rows.add(k);seen_before.add(k)
        names[k].update(titles(r["title"]))
        token=source_url(r.get("original_url"))
        if token:
            groups.link(k,source_owner.setdefault(token,k))
    digests={}
    for table in (*TARGETS,"insane","overjoy"):
        path=tables/(table+".json")
        if not path.exists():
            if table in TARGETS:
                raise FileNotFoundError(path)
            continue
        digests[table]=sha(path)
        items=json.loads(path.read_bytes().decode("utf-8-sig"))
        if not isinstance(items,list):
            raise ValueError("표가 JSON 배열이 아닙니다: "+table)
        for r in items:
            k=str(r.get("md5","")).strip().lower()
            if not MD5.fullmatch(k):
                tiers[table+"_missing_md5"]+=1
                continue
            rows.add(k);groups.root(k);member[k].add(table)
            name_tokens=titles(r.get("title",""))
            names[k].update(name_tokens)
            url=source_url(r.get("url",""))
            if url:
                groups.link(k,source_owner.setdefault(url,k))
            base_title=min(name_tokens,key=lambda t:(len(t),t),default="")
            strong_title=len(base_title)>=3 and base_title not in GENERIC
            has_artist=bool((r.get("artist") or "").strip())
            qualified[k] |= strong_title and (has_artist or bool(url))
            rawsha=(r.get("sha256") or "").lower()
            if SHA.fullmatch(rawsha):
                other=sha_owner.setdefault(rawsha,k)
                groups.link(k,other);same_chart.link(k,other)
            for field in ("old_md5","new_md5","previous_md5","md5_old","md5_new"):
                for other in hashes(r.get(field)):
                    groups.link(k,other);same_chart.link(k,other)
            # 동봉 설치용 MD5만으로 두 채보의 타건/등급까지 같다고 간주하지 않는다.
            for other in hashes(r.get("org_md5")):
                groups.link(k,other)
    for k in sorted(rows):
        for token in names[k]:
            if token not in GENERIC:
                groups.link(k,token_owner.setdefault(token,k))
    quarantine=set()
    if raw_links:
        with raw_links.open() as f:
            for link in csv.DictReader(f,delimiter="\t"):
                a,b=link["md5"],link["other"]
                if a not in rows:raise ValueError("감사 범위 밖의 원본 MD5")
                if link["action"]=="merge" and b in rows:
                    groups.link(a,b)
                elif link["action"]=="quarantine" and not b:
                    quarantine.add(a)
                else:raise ValueError("알 수 없는 원본 감사 판정")
    all_by_family=defaultdict(list)
    for k in rows:
        all_by_family[groups.root(k)].append(k)
    # 약한 이름 유사성은 이미 알려진 원곡 사이의 집계나 옛 분할을 바꾸지 않는다.
    uncertain=set()
    old_roots={groups.root(k) for k in set(catalog)|seen_before}
    compact={}
    for k in sorted(rows):
        if names[k]:
            # 차분명이 붙기 전 가장 짧은 정규화 이름에서만 유사도를 잰다.
            token=min(names[k],key=lambda x:(len(x),x))
            if token not in GENERIC:
                compact[token]=groups.root(k)
    for a,b in near_candidates(compact):
        left,right=compact[a],compact[b]
        if left!=right:
            uncertain.update({left,right}-old_roots)
    roles={}; result=[]
    for family,keys in sorted(all_by_family.items()):
        known_keys=set(keys)&catalog.keys()
        old={hist[k] for k in keys if k in hist}
        olds={v[2] for v in old if v[1]}
        protected=any(not v[1] for v in old)
        novelty="known" if known_keys or seen_before.intersection(keys) else "candidate_new"
        if protected: role="historical_808"
        elif 4 in olds:role="historical_fold4"
        elif any(catalog[k][1]!="development" for k in known_keys) or seen_before.intersection(keys):
            role="historical_reserved"
        elif quarantine.intersection(keys):role="uncertain";novelty="unresolved"
        elif known_keys:role="historical_train"
        elif family in uncertain or not all(qualified[k] for k in keys):
            role="uncertain";novelty="unresolved"
        else:
            digest=hashlib.sha256((SEED+family).encode()).digest()
            role="new_holdout" if int.from_bytes(digest[:8],"big")%5==0 else "new_train"
        roles[family]=role
        for k in keys:
            state=("dev" if hist[k][1] else "external808") if k in hist else (
                "catalog" if k in catalog else "prior_coverage" if k in seen_before else "outside")
            fold=hist[k][2] if k in hist and hist[k][1] else -1
            result.append((k,family,role,fold,state,novelty,",".join(str(i) for i in sorted(olds)),same_chart.root(k)))
    result.sort()
    if len({r[0] for r in result})!=len(result) or len({(r[1],r[2]) for r in result})!=len(roles):
        raise ValueError("원곡군/차분 분할 중복")
    if any(row[2] in {"new_train","historical_train"} and (row[4]=="external808" or row[3]==4) for row in result):
        raise ValueError("보호 분할 오염")
    tab=io.StringIO();w=csv.writer(tab,delimiter="\t",lineterminator="\n")
    w.writerow(FIELDS);w.writerows(result)
    raw=tab.getvalue().encode()
    report=dict(seed=SEED,split_sha256=hashlib.sha256(raw).hexdigest(),table_sha256=digests,
                prepared_sha256=sha(prepared/"s_inputs.npz"),coverage_sha256=sha(coverage),
                old_raw_inventory_sha256=sha(raw_root/"final-inventory.json"),
                skipped=dict(tiers),old_catalog=len(catalog),old_timed=len(hist),historical_eval=sum(not v[1] for v in hist.values()),
                charts_by_role=dict(Counter(r[2] for r in result)),families_by_role=dict(Counter(roles.values())),
                table_charts_by_role={t:dict(Counter(r[2] for r in result if t in member[r[0]])) for t in digests},
                target_union_by_role=dict(Counter(r[2] for r in result if member[r[0]].intersection(TARGETS))),
                multi_old_dev_folds=sum(len(r[6].split(","))>1 for r in result if r[4]=="dev"))
    if raw_links:report["verified_source_links_sha256"]=sha(raw_links)
    return raw,report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("prepared","tables","coverage","output"):
        p.add_argument(k,type=Path)
    p.add_argument("--raw-links",type=Path)
    a=p.parse_args()
    if a.output.resolve().is_relative_to(HERE.parents[1]):
        raise ValueError("차분별 분할은 비공개 폴더에 저장합니다.")
    os.umask(0o077)
    data,report=build(a.prepared,a.tables,a.coverage,a.raw_links)
    a.output.mkdir(exist_ok=True,parents=True)
    atomic_new(a.output/"splits.tsv",data)
    atomic_new(a.output/"split-manifest.json",(json.dumps(report,indent=2,sort_keys=True)+"\n").encode())
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    main()
