"""저장소에 포함된 4키 실측의 분모, 지력 순위, 동작 수와 차트키 연결을 검산한다."""
from collections import Counter
from pathlib import Path

from summarize import SKILLS, read_tsv, summary


HERE = Path(__file__).resolve().parent


def main():
    rows = read_tsv(HERE / "ratings.tsv")
    expected = {"file_charts": 325, "unique_chartkeys": 324, "selected": 165,
                "selected_unique_chartkeys": 164, "selected_cj_first": 152, "selected_with_example": 164}
    assert summary(rows) == expected
    assert Counter(row["pack_id"] for row in rows) == {"3482": 61, "4481": 25, "5362": 123, "6076": 102, "7368": 14}
    for row in rows:
        cj, jack = float(row["Chordjack"]), float(row["JackSpeed"])
        assert int(row["selected"]) == (cj >= 20 and cj - jack >= 5 and jack <= cj * .8)
        assert abs(float(row["gap"]) - (cj - jack)) < 1e-6
        assert int(row["cj_rank"]) == 1 + sum(float(row[k]) > cj for k in SKILLS)
        assert sum(int(row[k]) for k in ("same_grip", "changed_shared", "disjoint")) == int(row["chord_pairs"])
        assert int(row["transferred"]) <= int(row["linked_triples"])
    eo = read_tsv(HERE / "eo.tsv")
    source = {(r["pack_id"], r["chartkey"]) for r in rows}
    extra = read_tsv(HERE / "extra4850.tsv")
    extra_keys = {r["chartkey"] for r in extra}
    assert len(extra) == len(extra_keys) == 17
    for row in eo:
        kind, pack = row["source_pack"].split(":")
        if kind == "smo":
            assert (pack, row["chartkey"]) in source
        else:
            assert kind == "eo" and pack == "4850" and row["chartkey"] in extra_keys
    assert len(eo) == 155
    assert {r["chartkey"] for r in eo if r["source_pack"] == "eo:4850"} == extra_keys
    target = next(r for r in extra if r["chart_id"] == "359079")
    assert target["difficulty"] == "Beginner" and float(target["jackspeed"]) > float(target["chordjack"]) + 10
    prior = read_tsv(HERE / "native515.tsv")
    baseline = {(r["chartkey"], r["timed_rows_sha256"]): r for r in rows}
    common = []
    for old in prior:
        key = old["chartkey"], old["timed_rows_sha256"]
        new = baseline.pop(key)
        cj, js = float(old["Chordjack"]), float(old["JackSpeed"])
        if cj >= 20 and cj - js >= 5 and js <= .8 * cj and int(new["selected"]):
            common.append(old["chartkey"])
    assert not baseline and len(common) == 148 and len(set(common)) == 147
    controls = read_tsv(HERE / "controls.tsv")
    assert len(controls) == 8 and all(int(r["direct_cj_js_equal"]) for r in controls)
    print(f"4키 {len(rows)}차분, 선별 {expected['selected_unique_chartkeys']}고유 키, EO 연결 {len(eo)}, 합성 8개 검산 완료")


if __name__ == "__main__":
    main()
