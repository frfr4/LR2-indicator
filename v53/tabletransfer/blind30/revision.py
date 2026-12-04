"""최초 판정, 사후 주축 정정, 동결된 S 표시에 대한 명시적 허용을 별도로 센다."""
import argparse
import hashlib
import json
from pathlib import Path

from review import AXES, KEY, evaluate, read_scores, score


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(labels_file, feedback_file):
    # 최초 판정과 공개 대조표의 번호·MD5·해시는 원래 평가기에서 확인한다.
    baseline = evaluate(labels_file, KEY, None)
    labels = json.loads(labels_file.read_bytes())["labels"]
    feedback = json.loads(feedback_file.read_bytes())
    if feedback["blind_labels_sha256"] != digest(labels_file):
        raise ValueError("최초 블라인드 판정 파일이 다릅니다")
    by_id = {r["id"]: r for r in labels}
    changed_ids = set()
    exceptions = {}
    for item in feedback["changes"]:
        i = item["id"]
        if i in changed_ids or by_id[i]["md5"] != item["md5"]:
            raise ValueError("피드백 번호·MD5 불일치 또는 중복")
        changed_ids.add(i)
        for role in ("primary", "secondary"):
            key = "replace_" + role
            if key in item:
                by_id[i][role] = item[key]
        if "acceptable_leader" in item:
            allowed = set(item["acceptable_leader"])
            if not allowed or allowed-set(AXES):
                raise ValueError("허용 축 표기 오류")
            exceptions[i] = allowed

    updated, detail = score(labels, read_scores(KEY))
    usable = [r for r in detail if "hit" in r]
    additional = sum(not r["hit"] and bool(set(r["winners"]) & exceptions.get(r["id"],set())) for r in usable)
    strict, total = updated["hits_and_denominators"]["주축_또는_결합"]
    return {
        "frozen_s_sha256": digest(KEY),
        "assessed_charts": len(labels),
        "feedback_items": len(changed_ids),
        "initial_hits_total": baseline["hits_and_denominators"]["주축_또는_결합"],
        "revised_explicit_primary_hits_total": [strict,total],
        "revised_plus_accepted_current_display": [strict+additional,total],
        "unconfirmed_close_margin_counted_as_hit": False,
    }


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial_labels",type=Path)
    parser.add_argument("private_feedback",type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.initial_labels,args.private_feedback),ensure_ascii=False,indent=2))
