"""공개 합성 결과, 모델 지문 및 처음 동결한 4개 후보의 공통 분모를 재검산한다."""
import csv
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    report=json.loads((HERE/"results.json").read_bytes())
    controls=HERE/"controls.tsv"
    assert sha(controls)==report["synthetic_controls_sha256"]
    with controls.open() as f:
        rows={r["case"]:r for r in csv.DictReader(f,delimiter="\t")}
    assert len(rows)==79
    for speed in (6,12,24):
        for v,count in (("v1",219),("v2",117)):
            assert int(rows[f"anchored_chord-{speed}"][v+"_long_anchor_events"])==count
            for name in ("solo_trill","disjoint","triple_disjoint","one_tap"):
                r=rows[f"{name}-{speed}"]
                assert all(float(r[v+"_"+tag])==0 for tag in ("short_handoff","chord_core","long_anchor"))
            assert int(rows[f"fixed_chord-{speed}"][v+"_chord_core_events"])==119
            assert int(rows[f"fixed_chord-{speed}"][v+"_long_anchor_events"])==234
            assert int(rows[f"handoff2-{speed}"][v+"_short_handoff_events"])==59
            assert int(rows[f"handoff3-{speed}"][v+"_short_handoff_events"])==39
            assert int(rows[f"triple_common2-{speed}"][v+"_chord_core_events"])==119
        assert float(rows[f"disjoint-{speed}"]["source_CHORD"])>0
    s=report["baseline"]
    tracks=report["candidates"]
    for tag,v in tracks.items():
        obs=v["protected"]
        for grp,n in (("confirm",545),("expanded_confirm",537),("isolated_confirm",450),("external_confirm",301)):
            assert obs[grp]["charts"]==n
        for key,n in (("user_top1",97),("specialist_top1",363),("jack_or_chord",397)):
            assert obs["historical"][key][1]==n
        assert obs["historical"]["peak"]["charts"]==428
        assert obs["blind30"]["revised_explicit"]["primary_or_joint"][1]==27
        for scheme in ("isolated_confirm","external_confirm"):
            assert all(obs[scheme][key][1]==s[scheme][key][1] for key in ("primary","positive","mention"))
    for v,model in (("v1",HERE.parent/"model/frozen.json"),("v2",HERE.parent/"model/v2/frozen.json")):
        fit=tracks[v]
        assert sha(model)==fit["frozen_inputs"]["frozen.json"]
        assert fit["raw"]["changed_axis_cells_gt_1e_8"]==fit["display_leader_changes_in_6420"]==0
        phy=report["physical"][v]
        assert phy["candidate_values"]==21564 and phy["native_cpp_frozen_max"]==phy["feature_replay_max"]==0
        assert phy["coefficients"]==dict(TECH=0.,CHORD=0.,JACK=0.)
        assert phy["clocks"]["all_charts"]==7353 and phy["clocks"]["changes"]==0
        assert phy["clocks"]["max_relative"]<1e-10
        assert all(phy["speed"][tag]["decrease"]==0 and phy["speed"][tag]["pairs"]==n for tag,n in (
            ("native",77040),("external",9216),("synthetic",888),("legacy",468)))
        for key in ("confirm","isolated_confirm","external_confirm","blind30"):
            assert fit["protected"][key]==s[key]
    local=report["local_speed"]
    assert local["home"]["charts"]==7188 and local["home"]["pairs"]==14376
    assert local["other128"]["charts"]==128 and local["other128"]["pairs"]==1280
    assert local["legacy"]["legacy_pairs"]==468
    assert local["controls"]["charts"]==86 and local["check"]["charts"]==12
    gauge=report["gauge"]
    assert gauge["equal_hard"]==gauge["equal_poor_adjacent_pairs"]==24
    assert gauge["nonincreasing_easy"]==gauge["available_easy_adjacent_pairs"]==21
    assert report["source_speed"]["real"]["pairs"]==86256
    assert report["source_legacy_speed"]["pairs"]==468
    assert report["source_legacy_speed"]["decreases"]==0
    print("79 합성 조건, 7,188 실물, 가산 2버전과 소스 2후보, 30·97·363·397·428 및 원곡 분모 일치")


if __name__=="__main__":
    verify()
