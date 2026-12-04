"""비공개 BMS와 선수 자료 없이 공개 집계가 같은 표본과 동결 후보를 가리키는지 검산한다."""
import csv
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"results"


def read(name):
    return json.loads((OUT/name).read_bytes())


def tsv(name):
    with (OUT/name).open() as f:
        return list(csv.DictReader(f,delimiter="\t"))


def main():
    raw=read("raw-inventory.json")
    native=json.loads((ROOT/"native/inventory.json").read_bytes())
    cohort=read("cohort-inputs.json")
    split=read("family-splits.json")
    frozen=read("learning/freeze.json")
    new=read("new-family-ranks/decision.json")
    assert raw["expected"]==raw["verified"]==native["table_unique"]==6350
    assert not raw["missing_reasons"] and not native["parse_failures"]
    assert raw["outside_prior_2835"]+native["old"]==cohort["native_rows"]==6420
    assert native["native_sha256"]==cohort["native"]==frozen["inputs"]["native.tsv"]
    assert split["split_sha256"]==cohort["split_sha256"]==frozen["inputs"]["splits.tsv"]
    assert native["source_table_sha256_verified"]==raw["table_sha256_verified"]==5031
    assert all(frozen[key]==0 for key in ("historical_808_targets_used","original_fold4_targets_used","new_holdout_targets_used"))
    assert new["source_predictions"]==frozen["predictions_sha256"]
    assert new["charts"]==split["charts_by_role"]["new_holdout"]==31
    assert new["families"]==split["families_by_role"]["new_holdout"]==30
    assert not new["loaded_absolute_targets"] and not new["further_training"]
    guide=tsv("crosswalk.tsv")
    lamps=tsv("grade-lamps.tsv")
    assert len(guide)==52 and len(lamps)==52 and len(tsv("peer-bands.tsv"))==25
    for table,total in (("satellite",2584),("stella",2447)):
        rows=[r for r in guide if r["table"]==table]
        for reference in ("insane","overjoy"):
            g=[r for r in rows if r["reference"]==reference]
            assert set(int(r["grade"]) for r in g)==set(range(13))
            assert sum(int(r["total"]) for r in g)==total
            for r in g:
                assert sum(json.loads(r["reference_grade_counts"]).values())==int(r["matched"])
        for lamp in ("easy","hard"):
            scores=[r for r in lamps if r["table"]==table and r["lamp"]==lamp]
            assert sum(int(r["listed"]) for r in scores)==total
            assert sum(int(r["native_n"]) for r in scores)==total
    for g in ("11","12"):
        row=next(r for r in lamps if (r["table"],r["level"],r["lamp"])==("stella",g,"easy"))
        assert int(row["S_le25.5"])==native["stella"][g]["easy_at_or_below_25_5"]
    nested=read("nested-s.json")
    best=read("anchor-best.json")
    head=read("anchor-native.json")
    residual=read("anchor-transfer.json")
    assert nested["charts"]==cohort["dev_charts"]==best["charts"]==1568
    assert nested["best_rows"]==best["raw_development_best_records"]==5047522
    assert head["frozen"]==best["source_candidate"]==residual["identity"]
    assert not residual["passed"] and not any(read("intervals.json")["eligible"].values())
    assert not read("multitask.json")["eligible"] and not best["protected_charts_used"]
    for rep in ("select","confirm"):
        m=residual["partitions"][rep]["metrics"]
        assert all(m["candidate"][k]["mae"]<m["S"][k]["mae"] for k in ("easy","hard","gap"))
        assert m["candidate"]["easy"]["strict_hits"]<m["S"]["easy"]["strict_hits"]
        native_rep=head["replications"][rep]
        assert native_rep["charts"]==nested["charts"]
        for lamp in ("easy","hard"):
            assert not any(native_rep["gauges"][lamp]["display_mismatches"].values())
    print("공식 4표 원본 6,350개, C++ 6,420개, 26개 등급, 보류 30원곡군 확인")
    print("새 분할 S보다 두 분할 세 MAE가 줄었지만 EASY 엄격 적중은 감소. 제품 S 유지.")


if __name__=="__main__":
    main()
