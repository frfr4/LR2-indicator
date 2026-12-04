"""기존 7,188개 밖에서 사람이 타수를 명시한 SP7 원본과 실제 반복 구절을 동결 후 대조한다."""
import argparse
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
from itertools import groupby
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import unicodedata
from annotations import classify, SPLIT, WITHHOLD, WRONG_OBJECT, KANJI
from build import HERE,VERIFIED

sys.path.insert(0,str(HERE.parents[1]/'data'))
from split import read,write,sha
from external_fetch import sources,Viewer,active,P2,KEY67
import external_groups
from families import titles,GENERIC

EXCLUDE=re.compile(r"以内|以上|くらい|約.{0,3}連打|程度|[~～〜]|非対応|皿連打|LN連打|5鍵|5key|DP|ダブル",re.I)
SEED="OpenLR2/jackruns/explicit-external/v1/"
SNAPSHOT="111663f81efcd5e957d2182ff5581fec07c0f7e8285b3a6ac662caa6514a4942"


def setup(p):
    jr=p/'radarlearn-20261204/jackruns/sources'; corp=jr/'additional'
    seed_data=p/'radarlearn-20261204/data'
    corpus=seed_data/'external'
    files=sources(p)|{name:jr/'snapshots'/(name+'.json') for name in ('vertical','renda2')}
    assert sha(files['renda2'])==SNAPSHOT and sha(files['vertical'])==VERIFIED['vertical']
    known={r['md5'] for file in (p/'tabletransfer/splits.tsv',corpus/'charts.tsv') for r in read(file)}
    tags=defaultdict(list)
    preliminary=defaultdict(list)
    for source,file in files.items():
        for row in json.loads(file.read_bytes().decode('utf-8-sig')):
            m=(row.get('md5') or '').lower()
            if m in known or not re.fullmatch('[0-9a-f]{32}',m):continue
            for field in ('comment','tag'):
                text=str(row.get(field) or '')
                if EXCLUDE.search(text):continue
                # Freeze the original broad sampling query. Final numerical evidence below
                # excludes spaces after a table level or BPM and does not turn a range into a count.
                for chunk in SPLIT.split(unicodedata.normalize('NFKC',text)):
                    if WITHHOLD.search(chunk):continue
                    converted=re.sub(r"[二三四五六七八九](?=連打)",lambda v:v.group().translate(KANJI),chunk)
                    for match in re.finditer(r"(?<![\d.十二三四五六七八九百])([1-9]\d{0,2})\s*連打",converted):
                        if WRONG_OBJECT.search(converted[:match.start()].rstrip(" (")):continue
                        if re.match(r"(?:の|する)?(?:皿|スクラッチ|LN|ペダル)",converted[match.end():]):continue
                        if match[1] in {'2','3','4','5','8','9','16'}:
                            preliminary[m].append((int(match[1]),str(row.get('title') or '')))
                for kind,n,phrase,scope in classify(text):
                    if n and n in {'2','3','4','5','8','9','16'} and kind in ('short_explicit','counted_four_plus'):
                        tags[m].append((int(n),source,phrase,scope,str(row.get('title') or ''),str(row.get('sha256') or '')))
    chosen=[];seen=set()
    for n,quota in [(4,12),(3,15),(2,16),(5,5),(8,4),(9,3),(16,4)]:
        pool=sorted((m for m,vals in preliminary.items() if any(x[0]==n for x in vals)),key=lambda m:hashlib.sha256((SEED+m).encode()).digest())
        for m in pool:
            k=set().union(*(titles(x[1])-GENERIC for x in preliminary[m]))
            if len(k)==0 or min(map(len,k))<3 or k&seen or m in chosen:continue
            seen.update(k);chosen.append(m);quota-=1
            if quota==0:break
    return corp,corpus,files,tags,chosen


def obtain(corp,tags,selected):
    charts=corp/'charts';charts.mkdir(parents=True,mode=0o700,exist_ok=True)
    plan=corp/'selected.txt';blob=''.join(m+'\n' for m in selected)
    if plan.exists() and plan.read_text()!=blob:raise ValueError('고정 표본이 달라짐')
    plan.write_text(blob);log=corp/'retrieval.jsonl'
    old={r['md5']:r for r in map(json.loads,log.read_text().splitlines())} if log.exists() else {}
    viewer=Viewer()
    def get(m):
        status,raw=viewer.read(m);r=dict(md5=m,status=status)
        if raw is not None:
            expected={x[5].lower() for x in tags[m] if re.fullmatch('[0-9A-Fa-f]{64}',x[5])}
            actual=hashlib.sha256(raw).hexdigest()
            if expected and expected!={actual}:r['status']='table_sha_mismatch'
            elif active(P2,raw) or not active(KEY67,raw) or re.search(rb'(?mi)^#PLAYER[ \t]+[234]',raw):r['status']='unconfirmed_SP7'
            else:
                (charts/(m+'.bms')).write_bytes(raw)
                r.update(sha256=actual,size=len(raw),status='ok')
        return r
    with log.open('a') as f,ThreadPoolExecutor(max_workers=3) as pool:
        for r in pool.map(get,[m for m in selected if m not in old]):
            old[r['md5']]=r;f.write(json.dumps(r)+'\n');f.flush()
    return old


def link(p,src):
    if p.is_symlink():
        if p.resolve()!=src.resolve():raise ValueError(f'복원 링크 불일치 {p}')
    elif not p.exists():p.symlink_to(src)


def family_graph(p,corp,prior,files,selected,actual):
    graph=corp/'family-audit'; data=graph/'radarlearn-20261204/data'
    ext=data/'external';(ext/'charts').mkdir(parents=True,exist_ok=True,mode=0o700)
    base=p/'radarlearn-20261204/data'
    for k in ['coverage','identifiability-sources','tabletransfer']:link(graph/k,p/k)
    for k in ['charts.tsv','sources']:link(data/k,base/k)
    for k in ['nominated','nominated.tsv']:link(ext/k,prior/k)
    old_planned=(prior/'candidate-md5s.txt').read_text();(ext/'candidate-md5s.txt').write_text(old_planned+''.join(m+'\n' for m in selected))
    old_fetched=(prior/'retrieval.jsonl').read_text();(ext/'retrieval.jsonl').write_text(old_fetched+(corp/'retrieval.jsonl').read_text())
    for folder in [prior/'charts',corp/'charts']:
        for path in folder.glob('*.bms'):link(ext/'charts'/path.name,path)
    func=external_groups.sources;argv=sys.argv[:]
    try:
        external_groups.sources=lambda _:files
        sys.argv=[argv[0],str(graph)]
        import contextlib
        with (corp/'family-graph.log').open('w') as f,contextlib.redirect_stdout(f):external_groups.main()
    finally:
        external_groups.sources=func;sys.argv=argv
    rows=read(ext/'charts.tsv')
    old_ids={r['md5'] for r in read(prior/'charts.tsv')}
    oldroots={r['family'] for r in rows if r['md5'] in old_ids}
    new={r['md5']:r for r in rows if r['md5'] in actual}
    free={m:r['family'] for m,r in new.items() if r['role']=='external_confirm' and r['family'] not in oldroots}
    return free,new


def scoped(t,end,quote):
    if re.search('ラスト|終盤|後半',quote):return t>=2*end/3
    if re.search('序盤|前半',quote):return t<=end/3
    if '中盤' in quote:return end/3<=t<=2*end/3
    return True


def find_windows(rows,n,quote):
    # 길이가 n인 묶음과 더 긴 묶음 속 n타를 따로 확인한다.
    end=max((float(r['end_s']) for r in rows),default=0.);matches=[]
    for _,lane in groupby(rows,key=lambda r:r['lane']):
        seq=[]
        for r in lane:
            if r['step']=='1':seq=[]
            seq.append(r)
            if len(seq)<n-1:continue
            w=seq[-(n-1):]
            ms=[float(a['dt_ms']) for a in w];ms0=statistics.median(ms)
            a,b=float(w[0]['start_s']),float(w[-1]['end_s'])
            if max(ms)-min(ms)>max(.002,.01*ms0) or not scoped((a+b)/2,end,quote):continue
            if not all(int(v['prev_mask']) & int(v['mask']) & (1<<(int(v['lane'])-1)) for v in w):raise ValueError('지정 레인의 연속 타격이 아님')
            full=int(r['run_hits'])
            matches.append(dict(exact=int(full==n),lane=int(r['lane']),full_hits=full,start=a,end=b,ms=ms0))
    return matches


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('private',type=Path);parser.add_argument('extract',type=Path)
    a=parser.parse_args();p=a.private.resolve();corp,old,files,tags,selected=setup(p)
    retrieved=obtain(corp,tags,selected)
    actual={m for m,r in retrieved.items() if r['status']=='ok'}
    free,allnew=family_graph(p,corp,old,files,selected,actual)
    physical=[dict(md5=m,bms=str(corp/'charts'/(m+'.bms'))) for m in sorted(free)]
    write(corp/'physical.tsv',('md5','bms'),physical)
    write(corp/'physical-relative.tsv',('md5','bms'),(dict(md5=m,bms="charts/"+m+".bms") for m in sorted(free)))
    lookup=[]
    for m,family in sorted(free.items()):
        raw=subprocess.check_output([a.extract,'--detail',corp/'charts'/(m+'.bms')],text=True)
        rows=list(csv.DictReader(raw.splitlines(),delimiter='\t'))
        for n,source,quote,scope,title,_ in sorted(set(tags[m])):
            ws=find_windows(rows,n,quote)
            status='exact' if any(w['exact'] for w in ws) else 'within_longer' if ws else 'unverified'
            best=min(ws,key=lambda w:(1-w['exact'],w['start']),default={})
            lookup.append(dict(md5=m,family=family,hits=n,source=source,comment=quote,status=status,**best))
    fields='md5 family hits source comment status exact lane full_hits start end ms'.split()
    write(corp/'pairs.tsv',fields,lookup)
    statuses={}
    for r in lookup:
        key=(r['md5'],r['hits']); s=r['status']
        prior=statuses.get(key,'unverified')
        statuses[key]=max((prior,s),key=['unverified','within_longer','exact'].index)
    counts={str(n):dict(Counter(s for (m,k),s in statuses.items() if k==n)) for n in sorted({n for m,n in statuses})}
    info=dict(candidate_charts=len(selected),fetch=Counter(r['status'] for r in retrieved.values()),
              confirmed_sp7=len(actual),connected_or_uncertain=len(allnew)-len(free),
              disjoint_charts=len(free),disjoint_families=len(set(free.values())),charts_by_hits_and_reproduction=counts,
              method="native catalog seed, equal intervals within 1% or 2 microseconds; start/middle/end = thirds",
              planned_sha256=sha(corp/'selected.txt'),pairs_sha256=sha(corp/'pairs.tsv'),probe_sha256=sha(a.extract),
              snapshots={k:sha(f) for k,f in files.items()})
    (corp/'summary.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n');print(json.dumps(info))


if __name__=='__main__':
    os.umask(0o077);main()
