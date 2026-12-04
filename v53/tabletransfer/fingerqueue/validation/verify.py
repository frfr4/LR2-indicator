"""제품 기준, 엄격 경계, 세 원곡 분모 및 동결 해시의 공개 교차검산."""
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def verify():
    result=json.loads((HERE/"result.json").read_text())
    previous=json.loads((HERE.parents[2]/"generalize/results/decision.json").read_text())
    full=result["cohorts"]["original808"]
    for label,(v,_) in previous["comparison"].items():
        assert round(full["seven"]["S"][label],5 if label.endswith("mae") else 7)==v
    assert len(result["receipt"]["fingerqueue-20261204/predictions.tsv"])==64
    assert result["evaluation_models"]==["S","candidate","S_direct_bms"]
    assert result["fitting_updates_in_evaluation"]==0
    for which,n,orig,exp in (("original808",808,531,528),("expanded_no_fit",801,527,524),
                             ("expanded_no_base_development",778,511,510)):
        q=result["cohorts"][which]
        assert q["scope"]==dict(charts=n,original_families=orig,expanded_families=exp,removed=808-n)
        for lamp in ("EASY","HARD","HARD-EASY"):
            bands=q["gauge"][lamp]
            all_rows=bands["all"]
            assert sum(bands[k]["charts"] for k in ("below25","25to28","above28"))==all_rows["charts"]
            assert all_rows["charts"]==sum(all_rows["candidate_minus_S"][k] for k in ("better","worse","ties"))
            for model in result["evaluation_models"]:
                scores=all_rows[model]
                assert 0<=scores["median"]<=scores["p90"]<=scores["worst"]
                assert q["seven"][model][lamp+"_mae"]==scores["mae"]
                if lamp!="HARD-EASY":
                    assert 0<=scores["strict"]<=all_rows["strict_denominator"]
                    assert scores["strict"]==sum(bands[k][model]["strict"] for k in ("below25","25to28") if bands[k]["charts"])
                    for pop,suffix in (("public","_brier"),("unrated","_unrated_brier")):
                        odds=q["BEST"][lamp.lower()+"_"+pop]
                        assert odds["records"]>=odds["charts"] and 0<=odds[model]["brier"]<=1
                        assert q["seven"][model][lamp.lower()+suffix]==odds[model]["brier"]
    print("제품 S 기존 7지표, 보호 원곡 808·801·778, 엄격 경계 및 BEST 분모 검산 완료")


if __name__=="__main__":
    verify()
