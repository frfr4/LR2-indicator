"""EASY 보조 난도만 교체한 실제 S를 과거 개발 fold 4에서 1회 검증한다.

baseline은 기존 R·S를 해당 곡군 밖에서 다시 적합한다. evaluate는 검증 대상
예측을 동결한 뒤에만 해당 fold의 정답과 비교한다. 808개 정답은 사용하지 않는다.
"""
import argparse
import csv
import hashlib
import io
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0, str(V53 / "rounds"))
import common
from fit_s import BLEND, MODEL, Spec, design, infer, learn, predict


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def put(path, **data):
    buffer = io.BytesIO()
    np.savez_compressed(buffer, **data)
    common.atomic(path, buffer.getvalue())


def fit(d, train, test, j, spec, aux):
    z, w = design(d, j, spec)
    model = learn(z, w, d["F"][j], j, spec, d["pop"], d["Y"][:, j], train,
                  d["m"], aux, d["Y"][:, 1] if j == 0 else None)
    return infer(z[test], d["F"][j, test], model, spec)


def prediction(d, test, easy, hard, r):
    v = .8 * predict([easy, hard], d["m"], *BLEND) + .2 * r
    v[d["L"][test, 34] < 50, 0] = -1.
    return v


def stats(raw, truth, families):
    target = np.rint(100 * truth)
    err = np.rint(100 * raw) - target
    ab = np.abs(np.c_[err, err[:, 1] - err[:, 0]])
    records = {}
    for j, gauge in enumerate(("easy", "hard", "gap")):
        ok = np.isfinite(ab[:, j])
        ref = truth[:, 0 if j == 2 else j]
        bands = {"all": ok, "<4": ok & (ref < 4), "4..<15": ok & (ref >= 4) & (ref < 15),
                 "15..<25": ok & (ref >= 15) & (ref < 25), "25..28": ok & (ref >= 25) & (ref <= 28),
                 ">28": ok & (ref > 28)}
        for band, t in bands.items():
            if not np.any(t):
                continue
            v = ab[t, j]
            eligible = ref[t] <= 28
            limit = np.where(ref[t] < 25, 30, 20)
            records[(gauge, band)] = dict(n=int(t.sum()), families=len(np.unique(families[t])),
                mae=float(np.mean(v)/100), median=float(np.median(v)/100),
                p90=float(np.quantile(v, .9)/100), maximum=float(np.max(v)/100),
                strict=int(np.count_nonzero((v < limit) & eligible)) if j != 2 else None,
                strict_eligible=int(eligible.sum()) if j != 2 else None, mask=t)
    return records, ab


def bootstrap(delta, family):
    groups, idx, n = np.unique(family, return_inverse=True, return_counts=True)
    sums = np.bincount(idx, weights=delta)
    draw = np.random.default_rng(531426).integers(0, len(groups), (2000, len(groups)))
    return np.quantile(sums[draw].sum(1) / n[draw].sum(1), [.025, .975])


def verify_baseline(records):
    with (V53/"fingering/results/controlled.tsv").open() as f:
        row = next(r for r in csv.DictReader(f, delimiter="\t") if r["model"]=="S" and r["subset"]=="fold_4")
    for gauge in ("easy", "hard", "gap"):
        actual = records[(gauge, "all")]
        for stat in ("n", "mae", "median", "p90"):
            if abs(actual[stat] - float(row[f"{gauge}_{stat}"])) > .0000051:
                raise ValueError("기존 S 보호군 표 재현 실패")
        if gauge != "gap" and actual["strict"] != int(row[gauge+"_strict"]):
            raise ValueError("기존 S 엄격 성공 수 재현 실패")


def adjusted(path, ids, train, target, aux):
    allowed = train & ~np.isfinite(target)
    eligible = allowed & np.isfinite(aux[:, 0])
    lookup = {k: i for i,k in enumerate(ids) if allowed[i]}
    seen = set()
    delta = np.zeros(len(ids))
    statuses = {}
    with path.open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            k = row["md5"]
            if k in seen or k not in lookup:
                raise ValueError("중복 또는 훈련 범위를 벗어난 차분")
            seen.add(k)
            v = float(row["delta"])
            state = row["status"]
            if not np.isfinite(v) or not state:
                raise ValueError("유효하지 않은 조정값")
            i = lookup[k]
            delta[i] = v
            statuses[state] = statuses.get(state, 0) + 1
            if state not in {"supported", "insufficient", "no_existing_aux"}:
                raise ValueError("알 수 없는 지원 상태")
            if (state=="no_existing_aux") != (not eligible[i]) or (state!="supported" and v!=0.):
                raise ValueError("기존 지원·조정 상태 불일치")
    manifest = json.loads((path.parent/"adjustments-manifest.json").read_text())
    if manifest["sha256"] != digest(path) or manifest["counts"] != statuses:
        raise ValueError("동결된 조정 파일 검산 실패")
    for name in ("s_inputs.npz", "s_aux_4.npz"):
        if manifest["inputs"][name] != digest(Path(name)):
            raise ValueError("적합과 조정에 다른 원본 입력 사용")
    if seen != set(ids[allowed]):
        raise ValueError("기존 유효 보조값에 대한 조정 상태 누락")
    shifted = aux.copy()
    shifted[eligible, 0] += delta[eligible]
    if not np.array_equal(shifted[:, 1:], aux[:, 1:], equal_nan=True):
        raise ValueError("보조 신뢰도 변경")
    report = dict(received=len(seen), eligible=int(eligible.sum()),
                  nonzero_used=int(np.count_nonzero(delta[eligible])),
                  received_nonzero_without_original=int(np.count_nonzero(delta[allowed & ~eligible])),
                  statuses=statuses, sha256=digest(path))
    return shifted, report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage", choices=["baseline", "evaluate"])
    cli.add_argument("prepared", type=Path)
    cli.add_argument("private", type=Path)
    cli.add_argument("--adjustments", type=Path)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    prepared, private = args.prepared.resolve(), args.private.resolve()
    if private.is_relative_to(V53.parent):
        raise ValueError("저장소 외의 개인 폴더가 필요합니다")
    path = args.adjustments.resolve() if args.adjustments else None
    out = args.out.resolve() if args.out else None
    private.mkdir(parents=True, exist_ok=True)
    os.chdir(prepared)
    d = common.load()
    dev = d["dev"]
    train = dev & (d["fold"] != 4)
    test = dev & ~train
    if (len(dev), int(train.sum()), int(test.sum())) != (2835, 1640, 387):
        raise ValueError("개발 분할 불일치")
    if set(d["family"][train]) & set(d["family"][test]) or set(d["family"][dev]) & set(d["family"][~dev]):
        raise ValueError("곡군 누출")
    truth = d["Y"][test].copy()
    d["Y"][~train] = np.nan
    with np.load("s_aux_4.npz") as data:
        aux = [data["easy"], data["hard"]]
    if any(np.isfinite(a[~train, 0]).any() for a in aux):
        raise ValueError("검증용 차분에 훈련 보조값이 존재합니다")
    identity = common.data_hash([Path("s_inputs.npz"), Path("s_aux_4.npz"),
        V53/"fingering/fit_s.py", V53/"fingering/select_s.py", V53/"fingering/search.py",
        V53/"fingering/training.py", V53/"balance/fit_r.py", V53/"tempo/fit_gauge.py"])
    basepath = private / "baseline.npz"
    if args.stage == "baseline":
        r = [fit(d, train, test, j, Spec("none"), aux[j]) for j in range(2)]
        prior = predict(r, d["m"], .65, .5, .5)
        easy, hard = [fit(d, train, test, j, MODEL, aux[j]) for j in range(2)]
        baseline = prediction(d, test, easy, hard, prior)
        verify_baseline(stats(baseline, truth, d["family"][test])[0])
        put(basepath, md=d["md"][test], predictions=baseline, easy=easy, hard=hard, r=prior, identity=identity)
        print("기존 fold 4의 R·S와 세 오차·중앙·90백분위·엄격 적중 수 재현", flush=True)
        return
    if path is None or out is None:
        cli.error("evaluate에는 --adjustments와 --out이 필요합니다")
    with np.load(basepath) as src:
        if str(src["identity"])!=identity or not np.array_equal(src["md"], d["md"][test]):
            raise ValueError("기본 모형 서명 불일치")
        baseline, hard, prior = src["predictions"], src["hard"], src["r"]
    changed, adjustment = adjusted(path, d["md"], train, d["Y"][:,0], aux[0])
    candidate = prediction(d, test, fit(d, train, test, 0, MODEL, changed), hard, prior)
    if not np.array_equal(baseline[:,1],candidate[:,1]):
        raise ValueError("387개 HARD 원시 예측 변경")
    frozen = private / "candidate.npz"
    put(frozen, md=d["md"][test], predictions=candidate, adjustment=adjustment["sha256"], identity=identity)
    a, base_error = stats(baseline, truth, d["family"][test])
    b, candidate_error = stats(candidate, truth, d["family"][test])
    verify_baseline(a)
    all_rows = []
    for (gauge, band), ref in a.items():
        j = ("easy","hard","gap").index(gauge)
        t = ref["mask"]
        change = (candidate_error[t,j]-base_error[t,j])/100
        lo, hi = bootstrap(change, d["family"][test][t])
        for name, report in (("S",ref),("profile_easy",b[(gauge,band)])):
            all_rows.append([gauge, band, name, report["n"], report["families"],
                *[round(report[k],7) for k in ("mae","median","p90","maximum")],
                report["strict"], report["strict_eligible"], round(float(change.mean()),7),
                round(float(lo),7), round(float(hi),7)])
    better = {gauge+"_mae":b[gauge,"all"]["mae"]<a[gauge,"all"]["mae"] for gauge in ("easy","gap")}
    better.update({gauge+"_p90":b[gauge,"all"]["p90"]<=a[gauge,"all"]["p90"] for gauge in ("easy","gap")})
    better["easy_strict"]=b["easy","all"]["strict"]>=a["easy","all"]["strict"]
    better["hard_identical"]=bool(np.array_equal(candidate[:,1],baseline[:,1]))
    common.OUT=out;out.mkdir(parents=True,exist_ok=True)
    common.save("metrics.tsv", ["gauge","reference_band","recipe","charts","families","mae","median","p90","maximum",
                "strict_hits","strict_eligible","candidate_minus_S_mae","family_p025","family_p975"], all_rows)
    common.dump(out/"decision.json", dict(eligible=all(better.values()), tests=better,
        inputs=identity, adjustment=adjustment, original_development_holdout=387, external_808_used=0,
        baseline_sha256=digest(basepath), candidate_sha256=digest(frozen), new_configurations=1,
        reference_gauge_fits=4, new_easy_fits=1))
    print(json.dumps(better, ensure_ascii=False))


if __name__=="__main__":
    main()
