"""동결된 3축만 과거와 같은 원곡 경계, 공개 원천, 수동 주축 자료로 평가한다."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
COMMON = HERE.parents[1] / "validation"
sys.path.insert(0, str(HERE.parents[1] / "jackruns" / "validation"))
sys.path.insert(0, str(COMMON))

import numpy as np
from evaluate import data_inputs, save_once, sha, table
from evaluate_hold import labels_and_peak
from evidence import AXES
from panels import blind, historical


def candidate(source, original):
    rows = table(source)
    if set(rows[0]) != {"md5", *AXES}:
        raise ValueError("동결 8축 열 누락")
    pred = {r["md5"]: np.array([float(r[a]) for a in AXES]) for r in rows}
    if len(rows) != len(pred) or not set(pred) <= set(original):
        raise ValueError("대상 집합 또는 중복 오류")
    fixed = [AXES.index(a) for a in AXES if a not in {"JACK","CHORD","TECH"}]
    for k, v in pred.items():
        if not np.isfinite(v).all() or not np.allclose(v[fixed], original[k][fixed], rtol=0, atol=1e-8):
            raise ValueError("동결 범위 밖 변경 또는 비유한 예측")
    return pred


def evaluate(private, track):
    e, d, base, family, role = data_inputs(private)
    work = private / "jackroles-20261204"
    source = work / {"v1":"model","v2":"v2/model","source":"source","local":"local"}[track]
    frozen = source / "frozen.json"
    if not frozen.is_file():
        raise ValueError("사전 동결 기록이 필요합니다")
    x = d / "external"
    ext = {r["md5"]: np.array([float(r["axis_"+a.lower().replace("-","")]) for a in AXES])
           for r in table(x / "native.tsv")}
    combined_base = dict(base, **ext)
    pred = candidate(source/"predictions.tsv", combined_base)
    files = [frozen, source/"predictions.tsv"]
    if len(pred) == len(base):
        xf = source/"external-predictions.tsv"
        pred.update(candidate(xf, ext))
        files.append(xf)
    assert set(pred) == set(combined_base) and len(pred)==7188
    receipt = {f.name:sha(f) for f in files}
    model_spec=json.loads(frozen.read_bytes())
    if track in ("v1","v2"):
        expected=model_spec["predictions"]
    elif track=="source":
        expected={"predictions.tsv":model_spec["predictions_sha256"]}
    else:
        expected={"predictions.tsv":json.loads((source/"home.json").read_bytes())["prediction_sha256"]}
    for path in files[1:]:
        if expected[path.name]!=receipt[path.name]:
            raise ValueError("동결 제출물과 입력 지문 불일치")
    n = work / "validation" / track
    n.mkdir(parents=True,exist_ok=True)
    save_once(n / "held-receipt.json", receipt)
    # 선곡 표시의 센트 반올림과 반올림 전 동순위 판정은 서로 다른 비교다.
    raw_base={k:v.copy() for k,v in combined_base.items()}
    fields={"TECH":"tech_raw","CHORD":"chord_raw","JACK":"jack_raw"}
    for row in table(work/"baseline/raw-s.tsv"):
        for axis,field in fields.items():
            raw_base[row["md5"]][AXES.index(axis)]=float(row[field])
    if track=="local":
        for k,values in pred.items():
            for axis in ("TECH","CHORD"):
                j=AXES.index(axis)
                if abs(values[j]-raw_base[k][j])>1.e-8:
                    raise ValueError("국소 JACK 후보에서 보존한 축이 변함")
    raw_changes=np.array([abs(pred[k]-raw_base[k]) for k in sorted(pred)])
    raw_diagnostic={"changed_axis_cells_gt_1e_8":int(np.sum(raw_changes>1e-8)),
                    "maximum_delta":float(raw_changes.max()),
                    "changed_native_leaders":sum(not np.array_equal(v==v.max(),pred[k]==pred[k].max())
                                                 for k,v in raw_base.items() if k in base)}
    def cents(v):
        return np.copysign(np.floor(np.abs(v)*100.+.5)/100.,v)
    for k,raw in raw_base.items():
        if not np.array_equal(cents(raw), combined_base[k]):
            raise ValueError("실제 제품 표시와 원시 기준의 별도 반올림이 다름")
    pred={k:cents(v) for k,v in pred.items()}
    extcharts = table(x / "charts.tsv")
    extfamily = {r["md5"]:r["family"] for r in extcharts}
    wide = {r["md5"]:r["family"] for r in table(x / "old-crosswalk.tsv")}
    roles = defaultdict(set)
    for k in base:
        roles[wide[k]].add(role[k])
    train = {wide[k] for k in base if role[k] in ("train", "select")}
    cf = {k for k in base if role[k]=="confirm"}
    clean = {k for k in cf if wide[k] not in train}
    isolated = {k for k in clean if roles[wide[k]]=={"confirm"} and wide[k] not in set(extfamily.values())}
    assert (len(cf),len(clean),len(isolated)) == (545,537,450)
    prior = json.loads((e / "validation/comparison.json").read_bytes())
    ruler = prior["ruler_intercept_slope"]
    protected = {}
    for name, ids, fam in [("confirm",cf,family),("expanded_confirm",clean,wide),("isolated_confirm",isolated,wide)]:
        protected[name] = labels_and_peak(d/"confirm", pred, base, fam, ids, ruler)
    for phase in ("external_confirm", "example_eval"):
        ids = {r["md5"] for r in extcharts if r["role"]==phase}
        protected[phase] = labels_and_peak(x/phase, pred, ext, extfamily, ids, ruler)
    old = table(private / "blind30-followup-20261204/techgrip/splits.tsv")
    h = historical(old, base, pred, family)
    h_strict = historical([r for r in old if wide[r["md5"]] not in train], base, pred, wide)
    assert h["all"]["S"] == prior["results"]["S"]["historical"]["all"]["S"]
    b = blind(private, base, pred, family)
    compact = {}
    for scheme in ("S","candidate"):
        compact[scheme] = {}
        for tag in ("initial","revised_explicit"):
            t=b[scheme][tag]
            compact[scheme][tag]={k:t[k] for k in ("hits_and_denominators","single_axis","named_primary_in_top3")}
        compact[scheme]["permission_equal_display"] = b[scheme]["with_permission_on_identical_display"]
    out = dict(receipt=receipt,raw_diagnostic=raw_diagnostic, fixed_axis_cells=(7 if track=="local" else 5)*len(pred),
               changed_leaders=sum(not np.array_equal(v==v.max(), pred[k]==pred[k].max()) for k,v in base.items()),
               protected=protected, historical=h["all"], historical_outside_blind=h["outside_blind_families"],
               historical_expanded=h_strict["all"], blind30=compact)
    save_once(n / "held.json", out)
    print("분리된 7,188차분과 30·97·363·397·428 재검산", sha(n/"held.json"))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private",type=Path)
    parser.add_argument("--track",choices=("v1","v2","source","local"),required=True)
    args=parser.parse_args()
    evaluate(args.private.resolve(),args.track)
