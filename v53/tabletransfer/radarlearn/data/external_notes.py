"""공개 7키 표·행사 해설에서 운지와 재타의 관찰 근거를 추출한다."""
import argparse
from collections import Counter
import csv
import hashlib
import html
import json
import os
from pathlib import Path
import re
import unicodedata
from urllib.parse import parse_qs, urlparse

ROLES = ("strong", "mention", "pattern")
# 각 항목은 해설에 적힌 동작/평가만 나타낸다. 최고축은 이 관찰에서 추론하지 않는다.
RULES = {
    ("strong", "technical_description"): r"テクニカル(?:な)?(?:配置|譜面)|テクニック譜面",
    ("strong", "fingering_demand"): r"運指崩し|運指難|運指力が(?:問われる|必要)|運指を(?:崩|切り替え)|指の入れ[替換]え",
    ("mention", "awkward_grip"): r"押し(?:づら|にく|辛|難|ずら)い|押し難[いさ]|配置難|癖(?:のある)?配置|クセ(?:のある)?配置",
    ("mention", "unusual_pattern"): r"^(?:クセ|癖)$",
    ("pattern", "mixed_rehits"): r"(?:微?縦連(?:打)?(?:複合|交じり|混じり|絡み)|複合(?:微)?縦連|連皿LN縦連|混フレ連打)",
    ("pattern", "broken_grip"): r"歯抜け(?:交互|デニム|同時押し)|変則(?:トリル|二重階段)",
    ("pattern", "one_hand_grip"): r"(?:右手|左手|片手).{0,8}(?:デニム|トリル|階段|拘束)|無理押し",
}
SIMPLE = re.compile(r"変拍子|階段|ガチ押[し]?|縦連|連打|リズム難")
NEGATED = re.compile(r"(?:ではな[いく]|わけではな|をなくし|なし|無し|不要|疑問|[?？])")
SECTIONS = re.compile(r"終盤|前半|後半|序盤|ラスト|中盤|局所|一部|#\d+")
VALID = re.compile("[0-9a-f]{32}")
SOURCE_URLS = {
    "khibine":"https://khibine.tobiiro.jp/table.html",
    "normal2":"https://bmsnormal2.syuriken.jp/table.html",
    "getaji":"https://getaji-bms-library.pages.dev/table_data.json",
    "minna":"https://auno653.github.io/minnanakayoku/",
}
# 공식 표와 행사 게시물의 링크, 차분 이름과 문장을 함께 확인한다.
# 구절은 원문 판독 재현용으로만 사용하며 채보별 제품 예외나 학습 목표에 들어가지 않는다.
EVENTS = (
    ("seventeen",127,324,"Seventeen++ [7keys ANOTHER]","strong","technical_rehits",
     ("7keys LN EXTRA、7keys ANOTHER譜面をプレイしました", "どちらも縦連のリズムが難しいテクニカルな譜面"),"listed_two"),
    ("techimo",140,343,"techいも [7K ANOTHER]","strong","technical_rehits",
     ("(SPH,SPA,SPI)", "Very tech minijacks"),"listed_three"),
    ("techimo",140,343,"techいも [7K ANOTHER]","pattern","mixed_rehits",
     ("A譜面は2連打コンセプトを踏襲した上で混フレ連打に発展",),"named_chart"),
    ("f0",144,46,"F0 CHA0S [INSANE]","strong","technical_description",
     ("[INSANE]譜面は", "非常にテクニカルで尖がった譜面", "爆速トリルに爆速縦連、爆速連皿"),"named_chart"),
    ("stellar",144,41,"Stellar Flare [7key ANOTHER]","strong","technical_description",
     ("[7key ANOTHER]譜面はテクニカルな配置が増加",),"named_chart"),
)


def annotations(text):
    """(근거강도, 동작, 구간범위, 원문 절) 목록. Uploader note/tag 전용."""
    norm=unicodedata.normalize("NFKC",str(text or ""))
    found=[]
    for token in re.split(r"[、,。;；/\n]",norm):
        token=token.strip()
        if not token or NEGATED.search(token): continue
        for (role,movement),pattern in RULES.items():
            if re.search(pattern,token):
                scope="section" if SECTIONS.search(token) else "unspecified"
                found.append((role,movement,scope,token))
    return found


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_rows(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def save_rows(path,rows,fields):
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,delimiter="\t",lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    p.add_argument("summary",type=Path,help="공개 가능 집계 JSON 출력")
    a=p.parse_args()
    os.umask(0o077)
    private=a.private.resolve()
    base=private/"radarlearn-20261204/data"
    out=base/"external-notes"
    if Path(__file__).resolve().parents[4] in out.parents:
        raise ValueError("원문·차분별 해설은 저장소 밖에 보존합니다.")
    out.mkdir(mode=0o700,parents=True,exist_ok=True)
    with (base/"charts.tsv").open() as f:
        roles={r["md5"]:r["role"] for r in csv.DictReader(f,delimiter="\t")}
    if len(roles)!=6420: raise ValueError("동결 분할 불일치")
    sources={"khibine":base/"sources/khibine.json","normal2":base/"sources/normal2.json",
             "getaji":private/"coverage/getaji.json","minna":out/"minna.json"}
    records={}
    info={}
    def put(md,name,role,movement,scope,field,text):
        key=(md,name,role,movement,scope,field,text)
        records[key]=dict(md5=md,source=name,role=role,movement=movement,scope=scope,field=field,
                          split=roles.get(md,"outside"),excerpt=text)
    for name,path in sources.items():
        rows=json_rows(path)
        counts=Counter()
        overlap=Counter()
        for row in rows:
            md=(row.get("md5") or "").lower()
            if not VALID.fullmatch(md):continue
            counts["valid_md5"]+=1
            fields=["comment","tag"]
            text=" ".join(str(row.get(k) or "") for k in fields).strip()
            if text:counts["has_comment_or_tag"]+=1
            natural=roles.get(md,"outside")
            overlap[natural]+=1
            if natural not in ("outside","train","select"):continue
            matched=False
            for key in fields:
                for role,movement,scope,fragment in annotations(row.get(key)):
                    put(md,name,role,movement,scope,key,fragment)
                    matched=True
            if text and not matched and SIMPLE.search(text):
                counts["simple_pattern_only_rows"]+=1
        info[name]={"url":SOURCE_URLS[name],"sha256":sha(path),"rows":len(rows),
                    "unique_md5":len({r["md5"].lower() for r in rows if VALID.fullmatch((r.get("md5") or "").lower())}),
                    "inventory":dict(counts),"md5_overlap_rows":dict(overlap)}
    kb=json_rows(sources["khibine"])
    event_meta={}
    for name,ev,n,title,role,movement,parts,scope in EVENTS:
        path=out/(name+".html")
        text=html.unescape(re.sub(r"<[^>]+>"," ",path.read_bytes().decode("cp932",errors="replace")))
        text=re.sub(r"\s+"," ",text)
        chart=[]
        for row in kb:
            q=parse_qs(urlparse(row.get("url") or "").query)
            if row["title"]==title and q.get("event")==[str(ev)] and q.get("num")==[str(n)]:
                chart.append(row)
        # 증거 구절을 같은 위치의 짧은 문맥에서 순서대로 확인한다.
        pat=r".{0,145}?".join(map(re.escape,parts))
        match=re.search(pat,text)
        if len(chart)!=1 or not match:raise ValueError(f"{name} 차분 범위·원문 재현 실패")
        md=chart[0]["md5"].lower()
        if roles.get(md,"outside") in ("outside","train","select"):
            put(md,"event_"+name,role,movement,scope,"original_play_comment",match.group())
        event_meta[name]={"url":f"https://manbow.nothing.sh/event/event.cgi?action=More_def&event={ev}&num={n}",
                          "sha256":sha(path),"table_link_and_comment_match":True}
    inventory=[]
    for r in sorted(records.values(),key=lambda r:(r["md5"],r["source"],r["movement"],r["field"],r["excerpt"])):
        inventory.append(r)
    save_rows(out/"evidence.tsv",inventory,["md5","source","role","movement","scope","field","split","excerpt"])
    def summarize(sub):
        return {"distinct_md5":len({r["md5"] for r in sub}),"md5_per_role":{
            role:len({r["md5"] for r in sub if r["role"]==role}) for role in ROLES}}
    frozen_ids=set()
    for role in ("train","select"):
        with (base/role/"labels.tsv").open() as f:
            frozen_ids.update(r["md5"] for r in csv.DictReader(f,delimiter="\t") if r["axis"]=="TECH")
    with (base/"external/charts.tsv").open() as f:
        external={r["md5"]:r for r in csv.DictReader(f,delimiter="\t")}
    with (base/"external/nominated.tsv").open() as f:
        panel=list(csv.DictReader(f,delimiter="\t"))
    for row in panel:
        path=base/"external/nominated"/(row["md5"]+".bms")
        raw=path.read_bytes()
        if hashlib.md5(raw).hexdigest()!=row["md5"]:raise ValueError("지정 원본 해시 오류")
        channels=set()
        for chan,objects in re.findall(rb"^#\d{3}([0-9A-Z]{2}):([0-9A-Z]+)",raw,re.M|re.I):
            if objects.strip(b"0"):channels.add(chan.upper())
        seven=all(b"1"+bytes([k]) in channels or b"5"+bytes([k]) in channels for k in b"1234589")
        p2=any(ch[:1] in (b"2",b"6") and ch[1:] in (b"1",b"2",b"3",b"4",b"5",b"6",b"8",b"9") for ch in channels)
        if not seven or p2:raise ValueError("SP 7키 원본 채널 불일치")
        family=external[row["md5"]]
        if family["source"]!="nominated" or family["role"]!="example_eval":
            raise ValueError("지정 차분은 예시 평가 전용입니다.")
        row.update(sha256=sha(path),split=roles.get(row["md5"],"outside"),sp7_channels="verified",
                   example_family=family["family"],existing_roles=family["old_roles"],
                   existing_families=family["old_families"])
    save_rows(out/"panel-provenance.tsv",panel,["md5","title","artist","url","source","sha256","split","sp7_channels","example_family","existing_roles","existing_families"])
    report={"usage":"post_freeze_reference_only","fits":0,"primary_labels":0,"split_sha256":sha(base/"charts.tsv"),
            "sources":info,"event_sources":event_meta,"roles":{s:summarize([r for r in inventory if r["split"]==s])
                for s in ("outside","train","select")},"by_source":{n:summarize([r for r in inventory if r["source"]==n])
                for n in list(sources)+["event_"+name for name in sorted(event_meta)]},
            "strong_in_train_select_already_axis_tech_in_v1":len({r["md5"] for r in inventory if r["role"]=="strong"}&frozen_ids),
            "nominated_bms":dict(total=len(panel),native_overlap=sum(r["split"]!="outside" for r in panel),
                                 md5_sp7_verified=len(panel),families=len({r["example_family"] for r in panel}),
                                 old_family_status=dict(Counter(r["existing_roles"] or ("old_catalogue_only" if r["existing_families"] else "no_known_link") for r in panel)),
                                 external_split_sha256=sha(base/"external/charts.tsv"),
                                 manifest_sha256=sha(out/"panel-provenance.tsv")),
            "evidence_sha256":sha(out/"evidence.tsv")}
    a.summary.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    main()
