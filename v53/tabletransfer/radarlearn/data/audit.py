"""개별 행을 공개하지 않고 역할·누수·원본 지문 및 근거의 범위를 검산한다."""
import argparse
from collections import Counter,defaultdict
import csv
import json
import math
from pathlib import Path
import re
from split import HERE,ROLES,read,sha


def summary(private):
    root=private/"radarlearn-20261204/data";ext=root/"external"
    split=read(root/"charts.tsv");by_md={r["md5"]:r for r in split}
    if len(by_md)!=len(split):raise ValueError("중복 차분")
    families=defaultdict(set)
    for r in split:
        families[r["family"]].add(r["role"])
        if r["role"] in ("train","select","confirm") and (r["legacy_family"]!="0" or r["blind30_family"]!="0"):
            raise ValueError("차단 곡군 유입")
    if any(len(v)!=1 for v in families.values()):raise ValueError("기존 원곡 역할 중첩")
    walk=read(ext/"old-crosswalk.tsv");old_roles=defaultdict(set)
    assert {r["md5"] for r in walk}==by_md.keys()
    for r in walk:
        assert r["old_role"]==by_md[r["md5"]]["role"]
        old_roles[r["family"]].add(r["old_role"])
    mixed=Counter(r["old_role"] for r in walk if old_roles[r["family"]]&{"train","select"})
    old_rows=read(private/"blind30-followup-20261204/techgrip/splits.tsv")
    old_timed={r["md5"] for r in old_rows}; roles={}
    for role in ROLES:
        part=read(root/role/"charts.tsv"); labels=read(root/role/"labels.tsv"); hard=read(root/role/"hard.tsv")
        ids={r["md5"] for r in part};marked={r["md5"] for r in labels}
        assert ids=={m for m,r in by_md.items() if r["role"]==role} and marked<=ids
        assert len({(r["md5"],r["axis"],r["source"]) for r in labels})==len(labels)
        assert all(r["md5"] in ids and math.isfinite(float(r["hard"])) for r in hard)
        roles[role]=dict(charts=len(ids),families=len({r['family'] for r in part}),labeled=len(marked),
                         unlabeled=len(ids-marked),hard=len(hard),labels=len(labels),
                         labeled_outside_prior_2835=len(marked-old_timed),evidence=Counter(r['evidence'] for r in labels),
                         declared_tech=sum(r['axis']=='TECH' for r in labels),
                         explicit_primary=sum(r['evidence']=='primary' for r in labels),labels_sha256=sha(root/role/'labels.tsv'))
    external_rows=read(ext/"charts.tsv"); confirm=[r for r in external_rows if r["role"]=="external_confirm"]
    newfam={r["family"] for r in confirm}
    assert all(not r["old_roles"] and not r["old_families"] for r in confirm)
    assert newfam.isdisjoint(old_roles) and newfam.isdisjoint(r["family"] for r in external_rows if r["role"]!="external_confirm")
    e=read(ext/'external_confirm/labels.tsv');ids={r['md5'] for r in confirm}
    assert {r['md5'] for r in e}==ids
    blob=json.loads((ext/'groups.json').read_bytes()); native=json.loads((ext/'external.json').read_bytes())
    paths=read(ext/"physical-relative.tsv")
    for r in paths:
        import hashlib
        if hashlib.md5((ext/r["bms"]).read_bytes()).hexdigest()!=r["md5"]:raise ValueError("외부 원본 불일치")
    assert {r["md5"] for r in paths}=={r["md5"] for r in external_rows}
    with (ext/'native.tsv').open() as f:
        reader=csv.DictReader(f,delimiter='\t')
        assert len(reader.fieldnames)==245
        received=[]
        for r in reader:
            received.append(r['md5'])
            assert all(math.isfinite(float(v)) for k,v in r.items() if k!='md5')
        assert received==[r['md5'] for r in paths]
    current_keys={m for m in by_md}
    assert current_keys.isdisjoint(received)
    fresh_notes=json.loads((root/'sources/gachi.json').read_bytes())
    full_gachi={r['md5'].lower() for r in fresh_notes if re.fullmatch('[0-9a-fA-F]{32}',r.get('md5',''))}
    old_arm={r.strip() for r in (HERE.parents[2]/'field/arm.tsv').read_text().splitlines()[1:]}
    return dict(native_charts=len(split),roles=roles,split_sha256=sha(root/'charts.tsv'),
                historical_panels=json.loads((root/'split.json').read_bytes())['excluded_by_id'],
                new_graph_train_or_select_overlap={k:mixed[k] for k in ('confirm','legacy_eval','blind30')},
                source_sha256=blob['sources'],external_planned=blob['planned'],retrieval=blob['retrieval'],
                external_roles=blob['role_charts'],external_families=blob['role_families'],
                nominated=blob['nominated'],nominated_also_drawn=blob['nominated_also_drawn'],
                external_native=len(received),external_native_sha256=sha(ext/'native.tsv'),
                external_charts_sha256=sha(ext/'charts.tsv'),relative_sources_sha256=sha(ext/'physical-relative.tsv'),
                old_crosswalk_sha256=sha(ext/'old-crosswalk.tsv'),external_confirm_labels=len(e),
                external_confirm_evidence=Counter(r['evidence'] for r in e),external_confirm_label_sha256=sha(ext/'external_confirm/labels.tsv'),
                external_confirm_hard=native['roles']['external_confirm']['hard'],
                gachi_full_current=len(full_gachi),gachi_prior_catalog=len(old_arm),gachi_old_still_registered=len(old_arm&full_gachi),
                gachi_registration_new_to_v1={role:sum(m in full_gachi-old_arm and r['role']==role for m,r in by_md.items()) for role in ROLES})


def counts(a):
    r=a['roles']
    assert sum(v['charts'] for v in r.values())==a['native_charts']==6420
    assert all(v['labeled']+v['unlabeled']==v['charts'] and sum(v['evidence'].values())==v['labels'] for v in r.values())
    assert a['external_planned']==sum(a['retrieval'].values())
    assert a['external_native']==sum(a['external_roles'].values())==a['retrieval']['ok']+a['nominated']-a['nominated_also_drawn']
    assert a['external_roles']['external_confirm']==301 and a['external_families']['external_confirm']==300
    assert a['external_confirm_hard']==0 and a['new_graph_train_or_select_overlap']==dict(confirm=8,legacy_eval=21,blind30=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path,nargs='?');p.add_argument('--save',action='store_true')
    a=p.parse_args();pub=HERE/'summary.json'
    if a.private:
        actual=summary(a.private);counts(actual)
        if a.save:pub.write_text(json.dumps(actual,indent=2,sort_keys=True)+"\n")
        elif actual!=json.loads(pub.read_bytes()):raise ValueError("공개 집계와 다릅니다")
    else:
        if a.save:p.error('비공개 입력이 필요합니다')
        counts(json.loads(pub.read_bytes()))
    print("공통 6,420개·외부 768개·독립 301차분/300곡군 검산 통과")


if __name__=="__main__":main()
