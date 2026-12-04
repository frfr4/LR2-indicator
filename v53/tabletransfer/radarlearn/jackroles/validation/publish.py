"""네 동결 예측의 동일 채점 및 합성 결과에서 개별 실물 응답 없는 공개 집계를 만든다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRACKS = ("v1","v2","source","local")


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False)+"\n")


def first_and_denominator(data):
    return [data.get("named_first",0),data["charts"]]


def metrics(held, model):
    out = {}
    key = "labels" if model=="candidate" else "S_labels"
    for label, panel in held["protected"].items():
        labels = panel[key]
        out[label] = {"charts":panel["charts"],"families":panel["families"]}
        for evidence, rows in labels.items():
            out[label][evidence] = first_and_denominator(rows)
        peak = panel["reference_peak"]
        if isinstance(peak,dict) and model in peak:
            out[label]["reference_peak"] = peak[model]
        else:
            out[label]["reference_peak"] = None
    for label in ("historical","historical_outside_blind","historical_expanded"):
        h = held[label]
        out[label] = dict(h[model], peak=h["peak"][model])
        if model=="candidate":
            out[label]["family_delta_and_ci"] = h["peak"]["mae_comparison"]
    blind = held["blind30"][model]
    out["blind30"] = {tag: {
        "primary_or_joint":blind[tag]["hits_and_denominators"]["주축_또는_결합"],
        "single_TECH":blind[tag]["single_axis"]["TECH"],
        "joint_both_top2":blind[tag]["hits_and_denominators"]["결합두축_상위2"],
        "explicit_primary_top3":blind[tag]["named_primary_in_top3"],
    } for tag in ("initial","revised_explicit")}
    out["blind30"]["with_permission"] = blind["permission_equal_display"]
    return out


def publish(private):
    p = private / "jackroles-20261204/validation"
    reports = {tag:read(p/tag/"held.json") for tag in TRACKS}
    data = dict(baseline=metrics(reports["v1"],"S"),candidates={})
    for tag, held in reports.items():
        data["candidates"][tag] = dict(
            held_sha256=sha(p/tag/"held.json"),frozen_inputs=held["receipt"],
            raw=held["raw_diagnostic"],display_leader_changes_in_6420=held["changed_leaders"],
            protected=metrics(held,"candidate"),
        )
    data["physical"] = {v: read(p/v/"physical.json") for v in ("v1","v2")}
    data["gauge"] = read(p/"gauge.json")
    data["archived_controls"] = dict(total_adjacent=1401, layouts_and_actions=582,
        verifier="v53/fingering/archive_check.py")
    local=p.parent/"local"
    data["local_speed"]={tag:read(local/(tag+".json")) for tag in ("home","check","controls","other128")}
    audit=read(local/"audit.json")
    data["local_speed"]["legacy"]={k:audit[k] for k in ("legacy_pairs","legacy_reversals","legacy_minimum","isolated_max_difference")}
    source = read(HERE.parent/"source/checks.json")
    data["source_speed"] = source["six_layout_speed"]
    data["source_legacy_speed"] = read(p/"source/legacy.json")
    data["source_chord_extreme"] = source["largest_chord_diagnostic"]
    conditions = {}
    for version in ("v1","v2"):
        with (p/version/"synthetic.tsv").open() as f:
            conditions[version] = list(csv.DictReader(f,delimiter="\t"))
    with (p/"source/synthetic.tsv").open() as f:
        source_cases={r["case"]:r for r in csv.DictReader(f,delimiter="\t")}
    path = HERE/"controls.tsv"
    with path.open("w",newline="") as f:
        writer=csv.writer(f,delimiter="\t",lineterminator="\n")
        base=("case","hz","rows","heads","total","rank")
        features=("short_handoff","chord_core","long_anchor")
        detail=("", "_events", "_keyboard_range", "_controller_range")
        writer.writerow([*base,*[track+"_"+axis for track in ("S","source") for axis in ("TECH","CHORD","JACK")],
            *[ver+"_"+field+suffix for ver in conditions for field in features for suffix in detail]])
        for one,two in zip(*conditions.values(),strict=True):
            assert all(one[x]==two[x] for x in base)
            writer.writerow([*[one[x] for x in base],
                *[one["s_"+axis] for axis in ("TECH","CHORD","JACK")],
                *[source_cases[one["case"]][axis] for axis in ("TECH","CHORD","JACK")],
                *[r[field+suffix] for r in (one,two) for field in features for suffix in detail]])
    data["synthetic_controls_sha256"] = sha(path)
    dump(HERE/"results.json",data)


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("private",type=Path)
    publish(a.parse_args().private.resolve())
