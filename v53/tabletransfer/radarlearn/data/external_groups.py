"""동결된 신규 표본을 과거 원곡군 및 사후 지목된 행사 예시와 분리한다."""
import argparse
from collections import Counter,defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import sys
from external_fetch import sources
from split import HERE,V53,read,sha,write

sys.path.insert(0,str(HERE.parents[1]))
from families import Groups,GENERIC,titles,source_url,hashes,TITLE_LINE
from family_sources import ARTIST_LINE,words,artist_key,wave_signature,related
import cohort
from native.audit import active,P2,KEY67


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private",type=Path)
    a=ap.parse_args();p=a.private.resolve();root=p/"radarlearn-20261204/data"; ext=root/"external"
    required=ext/"candidate-md5s.txt"; planned=set(required.read_text().splitlines())
    fetched={r["md5"]:r for r in map(json.loads,(ext/"retrieval.jsonl").read_text().splitlines())}
    if planned!=fetched.keys():raise ValueError("확정 추출 목록 수집 중")
    nominated={r["md5"]:r for r in read(ext/"nominated.tsv")}
    assert len(nominated)==7
    current={r["md5"]:r for r in read(root/"charts.tsv")}
    old={r["md5"]:r["family"] for r in read(p/"tabletransfer/splits.tsv")}
    # Corrected table families comprise 6,749 MD5 including the historical catalogue.
    groups=Groups();owners={};reasons=Counter();links=set();tokens=defaultdict(set);artists=defaultdict(set)
    def bind(key,kind,v):
        if not v:return
        capsule=(kind,v);other=owners.setdefault(capsule,key)
        if other!=key:
            groups.link(key,other);reasons[kind]+=1
            if key not in old or other not in old: links.add((key,other,kind))
    for m, fam in old.items():
        bind(m,"old_family",fam)
    for m,r in current.items():bind(m,"union_family",r["family"])
    external=set(m for m,r in fetched.items() if r["status"]=="ok")
    keys=set(old)|external|set(nominated)
    for m in keys:groups.root(m)
    def add_title(m,title):
        names=titles(title)-GENERIC
        for part in re.split(r"[-～|]",title):
            if part and part!=title and len(part)>=3:
                names.update(titles(part)-GENERIC if title.startswith(part) else set())
        for n in names:
            if len(n)>=3 and n not in {"bms","bmsedit","bmsver"}:tokens[m].add(n)
    def metadata(m,r):
        add_title(m,str(r.get("title") or ""))
        artist=artist_key(str(r.get("artist") or "").casefold())
        if len(artist)>=2:artists[m].add(artist)
        bind(m,"original_url",source_url(r.get('url')))
        for field in ('org_md5','org_md5s'):
            for x in hashes(r.get(field)):bind(m,"original_md5",x)
        digest=str(r.get("sha256") or "").lower()
        if re.fullmatch("[0-9a-f]{64}",digest):bind(m,"table_sha256",digest)
    for m in sorted(keys):bind(m,"original_md5",m)
    metadata_files=list(sources(p).values())+[p/"tabletransfer/tables"/(s+".json") for s in ("satellite","stella","insane","overjoy")]
    for file in metadata_files:
        for r in json.loads(file.read_bytes().decode("utf-8-sig")):
            m=(r.get("md5") or "").lower()
            if m in keys:metadata(m,r)
    for m,r in nominated.items():metadata(m,r)
    for visible in [cohort.keyed(cohort.lines("original-titles.tsv")),cohort.archive_rows("personal-titles.tsv")]:
        for m,r in visible.items():
            if m in keys:add_title(m,r[0])
    rawfiles={}
    for d in [p/"identifiability-sources/charts",p/"identifiability-sources/external",p/"coverage",p/"tabletransfer/charts",ext/"charts",ext/"nominated"]:
        for path in d.glob("*.bms"):
            if path.stem in keys:rawfiles.setdefault(path.stem,path)
    assert set(current)<=rawfiles.keys() and external|set(nominated)<=rawfiles.keys()
    for m,file in sorted(rawfiles.items()):
        raw=file.read_bytes()
        if m in external or m in nominated:
            import hashlib
            if hashlib.md5(raw).hexdigest()!=m:raise ValueError("원본 MD5가 다름")
            if active(P2,raw) or not active(KEY67,raw):raise ValueError("7키 검증 실패 "+m)
        for t in words(raw,TITLE_LINE):add_title(m,t)
        for t in words(raw,ARTIST_LINE):
            artist=artist_key(t)
            if len(artist)>=2:artists[m].add(artist)
        sound,_=wave_signature(raw)
        if sound:bind(m,"rich_wav_set",sound)
    by_artist=defaultdict(set)
    for m,ts in tokens.items():
        for t in sorted(ts):bind(m,"normalized_title",t)
        for ar in artists[m]:by_artist[ar].add(m)
    for m in sorted(external|set(nominated)):
        for ar in artists[m]:
            for other in by_artist[ar]-{m}:
                if related(tokens[m],tokens[other]):
                    groups.link(m,other);links.add((m,other,"artist_related_title"))
    old_by_root=defaultdict(set); roles_by_root=defaultdict(set)
    for m in old:
        c=groups.root(m)
        old_by_root[c].add(old[m])
        if m in current:roles_by_root[c].add(current[m]["role"])
    examples={groups.root(m) for m in nominated}
    fields=("md5","family","role","source","old_families","old_roles")
    rows=[]
    for m in sorted(external|set(nominated)):
        fam=groups.root(m); before=old_by_root[fam];prior_roles=roles_by_root[fam]
        source="nominated" if m in nominated else "sample"
        if fam in examples:role="example_eval"
        elif not before:role="external_confirm"
        elif len(prior_roles)==1 and len(before)==1:role="related_"+next(iter(prior_roles))
        else:role="quarantine"
        if not tokens[m] or not artists[m]:role="quarantine"
        rows.append(dict(md5=m,family=fam,role=role,source=source,
                         old_families=",".join(sorted(before)),old_roles=",".join(sorted(prior_roles))))
    assert all(not r["old_families"] and not r["old_roles"] for r in rows if r["role"]=="external_confirm")
    walk=(dict(md5=m,family=groups.root(m),old_family=r["family"],old_role=r["role"])
          for m,r in sorted(current.items()))
    write(ext/"old-crosswalk.tsv",("md5","family","old_family","old_role"),walk)
    write(ext/"charts.tsv",fields,rows)
    write(ext/"family-links.tsv",("md5","other","evidence"),(dict(md5=m,other=o,evidence=e) for m,o,e in sorted(links)))
    for role in sorted({r["role"] for r in rows}):
        write(ext/role/"charts.tsv",fields,(r for r in rows if r["role"]==role))
    report=dict(planned=len(planned),retrieval=dict(Counter(r['status'] for r in fetched.values())),
                nominated=len(nominated),nominated_also_drawn=len(external&set(nominated)),
                role_charts=dict(Counter(r['role'] for r in rows)),
                role_families=dict(Counter(role for _,role in {(r['family'],r['role']) for r in rows})),
                old_universe=len(old),old_native=len(current),sources={f.name:sha(f) for f in metadata_files},
                sha256={f.name:sha(f) for f in (required,ext/'charts.tsv',ext/'family-links.tsv',ext/'retrieval.jsonl')})
    (ext/"groups.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))


if __name__=="__main__":main()
