"""비공개 BMS 없이 공개된 구절과 집계, 동결 실험 결과의 일관성을 검사한다."""
import json
from pathlib import Path
from runpy import run_path

HERE = Path(__file__).resolve().parent


def read(name):
    return json.loads((HERE / name).read_bytes())


def verify():
    ranges = read("cases/ranges.json")
    by_section = {(r["number"], round(r["timeline_s"][0], 1)): r for r in ranges}
    chord = by_section[18, 89.6]
    assert chord["rows"] == 66 and chord["counts"]["chord_events"] == 65
    handoff = by_section[22, 82.0]
    assert handoff["counts"] == dict(short_events=2, chord_events=0, anchor_events=0)
    anchor = by_section[25, 80.0]
    assert anchor["counts"] == dict(short_events=0, chord_events=0, anchor_events=2)
    accompaniment = by_section[23, 18.4]
    assert accompaniment["counts"]["short_events"] == 0
    assert any(
        event["blocks"] == ["33", "77", "33"] and event["other_rows"] == 2
        for event in accompaniment["projected_handoffs_with_accompaniment"]
    )
    context = read("cases/context.json")
    assert [(s["number"], s["timeline_s"], s["rows"]) for s in ranges] == [
        (s["number"], s["timeline_s"], s["rows"]) for s in context[:-1]
    ]
    assert all(s["key_heads"] >= s["rows"] for s in context)
    assert context[1]["counts"] == dict(short_events=3, chord_events=0, anchor_events=6)
    assert context[1]["crossing_anchors_by_lane"] == {"2": 3, "7": 3}
    assert context[1]["within_range_transfers"] == {"5>2": 1, "2>1": 1}
    assert context[-2]["counts"] == anchor["counts"]
    assert context[-1]["within_range_transfers"] == {"6>5": 1, "5>6": 1}
    case12 = read("cases/case12/result.json")
    assert case12["focus_edges"]["key_lanes"] == [1, 3, 5, 7]
    assert case12["focus_edges"]["interval_ms"][0] == 125.0
    roles = case12["jackroles"]["v2"]
    for rate in ("1.0", "1.3"):
        raw = roles[rate]["context"]
        assert (raw["short_events"], raw["chord_events"], raw["anchor_events"]) == (0, 11, 36)
        assert case12["native_double"]["focus"][rate][0] == 0
    for role in ("long_anchor", "chord_core"):
        assert abs(roles["1.3"]["context"][role] / roles["1.0"]["context"][role] - 1.3) < 1e-9
    sections = read("sections/results.json")
    assert sections["fits"] == 0 and sections["wiki"]["wiki_exact_md5"] == 61
    assert sections["localizations"]["directly_repeated_strokes_each"] == [2, 2]
    measures = read("measurement.json")
    assert measures["configurations"] == 12 * measures["charts"] == 86256
    assert measures["v1_anchor_windows"] - measures["v2_anchor_windows"] == measures["removed_windows"] == 2421
    assert measures["affected_charts"] == 309 and measures["short_and_chord_exact"]
    pairs = read("matched/summary.json")
    assert pairs["charts"] == 2067 and pairs["families"] == 1255
    fixed_anchor = next(
        pair for pair in pairs["within_chart_pairs_one_per_family"]
        if (pair["positive"], pair["control"]) == ("fixed", "anchor")
    )
    assert fixed_anchor["up"] == fixed_anchor["families"] == 4
    original, revised = read("model/frozen.json"), read("model/v2/frozen.json")
    assert original["settings"] == 8 and original["oof_axis_fits"] + original["full_axis_fits"] == 120
    assert sum(sum(cost.values()) for cost in revised["actual_refits"].values()) == 80
    assert revised["new_settings"] == 0 and revised["unchanged_axis_checkpoints_reused"] == 40
    assert revised["same_as_v1_predictions"] and not revised["development_pass"]
    diagnostic = read("source/v2/results.json")
    failure = diagnostic["diagnostic_previously_seen"]
    assert diagnostic["fits"] == 0 and not failure["in_train"]
    assert round(failure["v1"], 2) == 1912937.32 and round(failure["v2"], 2) == 381.91
    native = read("local/result.json")["full_speed"]
    assert native["all"]["pairs"] == native["all"]["charts"] * 6 * 2 == 86256
    assert native["original6420"]["pairs"] + native["additional768"]["pairs"] == native["all"]["pairs"]
    assert native["all"]["lower"] == 0 and len(native["layout_minimum"]) == 6
    assert native["separate_native_check_values"] == 12 * 6 * 3
    run_path(str(HERE / "validation" / "verify.py"), run_name="__main__")
    print("7키 구절의 코드잭·축연타·짤연타 및 실제 적합 횟수 일치")


if __name__ == "__main__":
    verify()
