"""비공개 주축·부축 판정과 동결한 축 순위를 비교한다. 기본 출력은 집계뿐이다."""
import argparse
import csv
import hashlib
import json
import math
import os
from collections import Counter
from pathlib import Path

AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
HERE = Path(__file__).resolve().parent
KEY = HERE / "v53s.csv"


def read_scores(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        result = {}
        for row in csv.DictReader(f, delimiter="\t" if path.suffix==".tsv" else ","):
            md5 = row.get("MD5") or row["md5"]
            scores = {axis: float(row[axis]) for axis in AXES}
            if md5 in result or not all(math.isfinite(s) for s in scores.values()):
                raise ValueError("중복 MD5 또는 유한하지 않은 점수")
            result[md5] = scores
        return result


def count_pair(counter, name, success):
    hits, n = counter.get(name, [0, 0])
    counter[name] = [hits + int(success), n + 1]


def score(labels, predictions):
    counts, single_axis, scopes = {}, {}, Counter()
    incorrect_winners = Counter()
    overall_winners = Counter()
    coverage = {}
    audit = []
    for row in labels:
        values = predictions[row["md5"]]
        primary, secondary = set(row["primary"]), set(row["secondary"])
        if not primary or primary & secondary or not (primary | secondary) <= set(AXES):
            raise ValueError("축 또는 주·부축 역할이 잘못됐습니다")
        ranks = {a: 1+sum(v>values[a] for v in values.values()) for a in AXES}
        winners = {a for a in AXES if ranks[a]==1}
        scopes[row["scope"]] += 1
        if row["scope"] not in ("overall","compound"):
            if row["scope"] not in ("tentative","layout"):
                raise ValueError("알 수 없는 판정 범위")
            audit.append({"id":row["id"], "scope":row["scope"], "ranks":ranks})
            continue
        # 결합형은 두 성분이 함께 상위 두 자리에 있어야 한다.
        compound = row["scope"]=="compound"
        if compound and len(primary)!=2:
            raise ValueError("두 성분의 결합을 기대합니다")
        covers = all(ranks[a]<=len(primary) for a in primary)
        hit = covers if compound else bool(winners & primary)
        count_pair(counts,"주축_또는_결합",hit)
        overall_winners.update(winners)
        if not hit:
            incorrect_winners.update(winners)
            count_pair(counts,"주축실패시_명시한부축최고",bool(winners & secondary))
        if compound:
            count_pair(counts,"결합두축_상위2",covers)
        else:
            count_pair(counts,"일반_최고축",hit)
            count_pair(counts,"일반_상위2에_주축포함", min(ranks[a] for a in primary)<=2)
            count_pair(counts,"일반_상위3에_주축포함", min(ranks[a] for a in primary)<=3)
            if len(primary)==1:
                count_pair(counts,"단일주축",hit)
                count_pair(single_axis,next(iter(primary)),hit)
            else:
                count_pair(counts,"공동주축_하나이상최고",hit)
                count_pair(counts,"공동주축_모두상위K",covers)
                if len(primary)==2:
                    count_pair(counts,"두주축_모두상위2",covers)
        explicit_order = [values[a]>values[b] for a in primary for b in secondary]
        if explicit_order:
            count_pair(counts,"모든주축이_모든부축보다높음",all(explicit_order))
        for axis in primary:
            count_pair(coverage,axis,ranks[axis]<=3)
        audit.append({"id":row["id"], "scope":row["scope"], "ranks":ranks, "hit":hit,
                      "winners":sorted(winners), "full_coverage":covers})
    return {"scopes":dict(scopes),"hits_and_denominators":counts,"single_axis":single_axis,
            "named_primary_in_top3":coverage, "winners":dict(overall_winners),
            "misses_by_model_winner":dict(incorrect_winners)},audit


def evaluate(labels_path, scores_path, detail):
    doc=json.loads(labels_path.read_bytes())
    key_sha=hashlib.sha256(KEY.read_bytes()).hexdigest()
    if doc["prediction_key_sha256"]!=key_sha:
        raise ValueError("판정이 가리키는 동결 대조표가 다릅니다")
    labels=doc["labels"]
    with KEY.open(encoding="utf-8-sig") as f:
        ids={int(r["번호"]):r["MD5"] for r in csv.DictReader(f)}
    if len(labels)!=30 or len(ids)!=30 or {r["id"]:r["md5"] for r in labels}!=ids:
        raise ValueError("번호와 MD5를 동결 대조표와 연결할 수 없습니다")
    predictions=read_scores(scores_path)
    if predictions.keys()!=set(ids.values()):
        raise ValueError("측정 차분 집합이 다릅니다")
    summary,individual=score(labels,predictions)
    if detail:
        dst=detail.resolve()
        if dst.is_relative_to(HERE.parents[2]):
            raise ValueError("개별 대조는 공개 저장소 밖에 작성하세요")
        with open(dst, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
            json.dump(individual,f,ensure_ascii=False,indent=2)
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("labels",type=Path)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--scores",type=Path,default=KEY)
    mode.add_argument("--frozen-replays",type=Path,help="S와 두 동결 후보의 전체 집계")
    p.add_argument("--private-detail",type=Path)
    args=p.parse_args()
    if args.frozen_replays:
        if args.private_detail:
            p.error("--private-detail은 단일 모형과 함께 사용합니다")
        if read_scores(args.frozen_replays/"v53s.tsv")!=read_scores(KEY):
            raise ValueError("재생한 S가 동결 대조표와 다릅니다")
        result={name:evaluate(args.labels,args.frozen_replays/(name+".tsv"),None)
                for name in ("v53s","axisroles","chordstudy")}
    else:
        result=evaluate(args.labels,args.scores,args.private_detail)
    print(json.dumps(result,ensure_ascii=False,indent=2))
