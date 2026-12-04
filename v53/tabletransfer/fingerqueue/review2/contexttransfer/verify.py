"""공개 원곡 표본·출처·사전 지정 집계와 독립 검산 결과를 검사한다."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def verify():
    r=json.loads((HERE/"result.json").read_bytes());v=r["identity"]
    assert v["protocol_sha256"]==hashlib.sha256((HERE/"protocol.md").read_bytes()).hexdigest()
    assert v["features_sha256"]=="373583a12cbaab4231802503948d352135d969937afb38da61e5fbf0f0729977"
    assert v["population"]["eligible"]==dict(train=2034,select=458)
    assert set(v["direct_targets"])=={"train","select"}
    assert all(x["TECH"]==x["CHORD"]==0 for x in v["direct_targets"].values())
    assert r["model_fits"]==20 and r["new_settings"]==1 and r["external_holdout_labels"]==0
    counts={"specialist":((130,698),(30,158)),"comments":((23,63),(2,20))}
    for label,n in counts.items():
        q=r["labels"][label];assert q["fits"]==10
        for rep,(a,b) in zip(("development_oof","prior_selection"),n,strict=True):
            s=q[rep]
            assert (s["first_class_charts"],s["second_class_charts"],s["charts"])==(a,b,a+b)
            assert s["families"]<=a+b and s["first_class_families"]<=a and s["second_class_families"]<=b
            assert abs(s["context_minus_speed_logloss"]-s["speed_and_context"]["log_loss"]+s["speed_only"]["log_loss"])<1e-12
    audit=json.loads((HERE/"audit.json").read_bytes())
    assert audit["checked_fits"]==20 and audit["new_fits"]==audit["family_overlap"]==0
    assert audit["max_metric_diff"]<1e-12 and audit["max_prediction_diff"]<1e-13
    print("두 전곡 출처 비교, 적합 20개, 원곡·채점 분모 검산 완료")


if __name__=="__main__":
    verify()
