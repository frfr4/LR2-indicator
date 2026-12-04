"""공개 탐색 이력에서 설정 수·재분할 선발·개발 진행 기준을 다시 계산한다."""
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
GAUGES = ("EASY", "HARD")
# 비공개 개발 중단점에서 모든 분할 집계와 대조한 원본 TSV(압축 해제)의 SHA-256.
TABLE_SHA = {"first":"b9b37844feaf7acb8f5809f4871ba3390aebaa0bd050b266733b590a7905694b",
             "second":"274610b379dcec1c1229d1ae9c94f7f7656d82168b272dd58b91a27ccef3f474",
             "joint":"776bf8bab8ef5714ee998543cf7b363d3e0898fdf2c0fc1ae276f8a71ca16515"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_table(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, delimiter="\t")


def values(row, fields):
    result = tuple(float(row[k]) for k in fields)
    require(all(math.isfinite(x) and x >= 0 for x in result), "유효하지 않은 탐색 수치")
    return result


def validate_metrics(report, counts):
    require([r["n"] for r in report] == counts, "공개 정답 표본 수가 다릅니다")
    for j, r in enumerate(report):
        require(0 <= r["median"] <= r["p90"] <= r["max"] and 0 <= r["mae"] <= r["max"], "오차 요약")
        if j < 2:
            require(isinstance(r["strict"], int) and 0 <= r["strict"] <= r["n"], "엄격 일치 수")


def first(path, report):
    grid = list(itertools.product(range(12), (35,100,250), (0.,1/3,2/3,1.), (.0003,.001,.003,.01,.03,.1,.3,1.),
                                  (.015,.04,.09,.18,.36,.72,1.44,2.88)))
    columns = ("mae","p90","anchor_mae","anchor_p90")
    params = ("view","common_min","precision_power","ridge","pair_weight")
    confirms = tuple("confirm_"+k for k in columns)
    initial, second, anchors = ({g:{} for g in GAUGES} for _ in range(3))
    for row in read_table(path):
        g, k = row["gauge"], int(row["id"])
        require(g in initial and 0 <= k < len(grid) and k not in initial[g], "1차 중복 또는 범위 밖 설정")
        require(tuple(float(row[f]) for f in params) == grid[k], "1차 ID와 실제 설정 불일치")
        r = initial[g][k] = values(row, columns)
        key = (grid[k][0], grid[k][3])
        require(anchors[g].setdefault(key, r[2:]) == r[2:], "같은 특징·벌점의 앵커가 달라졌습니다")
        if any(row[f] != "" for f in confirms):
            second[g][k] = values(row, confirms)

    def rank(x):
        return x[0]-x[2]+.15*(x[1]-x[3]), x[0]

    frozen = report["frozen"]
    for j, g in enumerate(GAUGES):
        require(len(initial[g]) == len(grid) == frozen["settings_per_gauge"], "1차 설정 누락")
        top = sorted(initial[g], key=lambda k:(*rank(initial[g][k]),k))[:12]
        require(sorted(top) == frozen["shortlist"][j] == sorted(second[g]), "1차 12개 재분할 후보")
        combined = {k:tuple(.5*(a+b) for a,b in zip(initial[g][k],second[g][k])) for k in top}
        winner = min(top,key=lambda k:(*rank(combined[k]),k))
        model = report["models"][j]
        require(winner == model["id"] == frozen["ids"][j], "1차 동결 ID")
        require(tuple(model[c] for c in ("view","support","trust","ridge","pair"))==grid[winner], "동결 계수 설정")
    require(frozen["selection_fold_fits"] == 2*4*len(grid) and frozen["confirmation_fold_fits"] == 2*4*12,
            "1차 게이지·분할 단위 적합 수")
    require((frozen["selection_families"],frozen["challenge_families"],report["challenge_charts"]) == (1128,268,387),
            "1차 개발 분리 집계가 다릅니다")
    prior, current = report["baseline"], report["candidate"]
    for metrics in (prior, current):
        validate_metrics(metrics, [196,196,196])
    changes = [n["mae"]-p["mae"] for p,n in zip(prior,current)]
    gate = max(changes)<=0 and min(changes)<0 and all(current[j]["strict"]>=prior[j]["strict"] for j in range(2))
    require(report["gate"] is gate, "1차 개발 판정")
    print(f"1차 게이지별 설정 {len(grid):,}개, 최초 73,728회 적합, 재분할 96회 적합, 동결 {frozen['ids']}, 진행 {gate}")


def second(path, report):
    views = (0,1,3,4,6,7,9,10)
    ridge = (.003,.015,.075,.375,1.875,9.375)
    grids = {"paired":list(itertools.product(views,(35,100,250),(0.,.67),ridge,(.002,.008,.032,.128,.512,2.048))),
             "anchors":list(itertools.product(views,ridge))}
    require(report["settings_per_gauge"] == len(grids["paired"]) and
            report["control_settings_per_gauge"] == len(grids["anchors"]), "2차 설정 개수")
    reference_counts = (795,785,785)
    tables = {(label,g):{} for label in grids for g in GAUGES}
    for row in read_table(path):
        label, g, k = row["model"], row["gauge"], int(row["id"])
        table = tables[label,g]
        require(0 <= k < len(grids[label]) and k not in table, "2차 중복 또는 범위 밖 설정")
        cols = ("view","common","trust","ridge","pair") if label=="paired" else ("view","ridge")
        require(tuple(float(row[c]) for c in cols) == grids[label][k], "2차 ID와 실제 설정 불일치")
        if label=="anchors":
            require(row["common"]==row["trust"]=="" and float(row["pair"])==0, "쌍 손실 없는 대조군")
        stats = []
        for rep in (0,1):
            r = values(row,[f"{f}_{rep}" for f in ("mae","p90","strict","n")])
            require(r[3]==reference_counts[GAUGES.index(g)] and r[2].is_integer() and r[2]<=r[3],
                    "정규화 분모 또는 적중 수")
            stats.append(r)
        table[k] = stats

    require(len(report["fold_reports"])==2 and (report["charts"],report["families"])==(1640,1128),
            "2차 개발 분할·평가 횟수")
    for (label,g), records in tables.items():
        j = GAUGES.index(g)
        require(len(records)==len(grids[label]), "2차 설정 누락")
        def loss(k, rep):
            mae,p90,hits,n = records[k][rep]
            return mae + .15*p90 - .30*hits/n
        top = sorted(records,key=lambda k:(loss(k,0),k))[:12]
        winner = min(top,key=lambda k:(max(loss(k,0),loss(k,1)),k))
        key = "selected" if label=="paired" else "anchor_controls"
        require(winner==report[key][j], "2차 재분할 동결 ID")
        if label=="paired":
            require(tuple(report["selected_models"][j])==grids[label][winner], "2차 동결 설정")
        for rep, r in enumerate(records[winner]):
            pooled = report["fold_reports"][rep][label][j]
            # TSV의 p90은 네 분할 분위수 평균이라 합쳐 계산한 JSON p90과 다를 수 있다.
            require(math.isclose(r[0],pooled["mae"],abs_tol=1e-12,rel_tol=0) and r[2]==pooled["strict"],
                    "동결 후보의 차분 가중 MAE·적중 수")
    gates = []
    for r in report["fold_reports"]:
        for name in ("S","anchors","paired"):
            validate_metrics(r[name], list(reference_counts))
        gates.append(all(c["mae"]<b["mae"] for b,c in zip(r["S"],r["paired"])) and
                     all(r["paired"][j]["strict"]>=r["S"][j]["strict"] for j in range(2)))
    require(report["gate"] is all(gates), "2차 양쪽 개발 분할 판정")
    print(f"2차 게이지별 쌍 설정 1,728개·앵커 48개, 두 번의 4분할 적합 28,416회, "
          f"동결 {report['selected']}, 분할 판정 {gates}")


def joint(path, report):
    grid = list(itertools.product(range(4), (.02,.12,.72,4.32,25.92), (.2,1.,5.), (.4,1.,2.5)))
    takes = {}
    require(report["settings"]==len(grid) and report["fold_fits"]==8*len(grid), "공동 설정·적합 횟수")
    for group in ("candidate","baseline"):
        require(len(report[group])==2, "공동 개발 분할 횟수")
        for metrics in report[group]:
            validate_metrics(metrics, [795,785,785])
    for row in read_table(path):
        k, rep = int(row["id"]), int(row["partition"])
        require(0 <= k < len(grid) and rep in (0,1) and (k,rep) not in takes, "공동 설정·분할 중복")
        require(values(row,("view","regularization","contrast_multiplier","huber"))==grid[k], "공동 설정 ID")
        mae = values(row,("easy","hard","gap"))
        p90 = values(row,("easy_p90","hard_p90"))
        hits = values(row,("easy_hits","hard_hits"))
        base = report["baseline"][rep]
        require(all(v.is_integer() and v <= b["n"] for v,b in zip(hits,base)), "공동 엄격 일치 수")
        passed = (all(v<b["mae"] for v,b in zip(mae,base)) and
                  all(q<=b["p90"] and h>=b["strict"] for q,h,b in zip(p90,hits,base)))
        require(str(int(passed))==row["passed"], "공동 분할 진행 표시")
        takes[k,rep] = (passed,sum(v-b["mae"] for v,b in zip(mae,base)))
        if k==report["selected"]:
            frozen = report["candidate"][rep]
            require(tuple(b["mae"] for b in frozen)==mae and tuple(b["p90"] for b in frozen[:2])==p90
                    and tuple(b["strict"] for b in frozen[:2])==hits, "공동 대표 후보 지표")
    require(len(takes)==2*len(grid), "공동 설정·분할 누락")
    eligible = [k for k in range(len(grid)) if all(takes[k,i][0] for i in (0,1))]
    winner = min(eligible or range(len(grid)), key=lambda k:(max(takes[k,i][1] for i in (0,1)),k))
    require(len(eligible)==report["eligible"] and bool(eligible) is report["passed"], "공동 진행 판정")
    require(winner==report["selected"] and grid[winner]==tuple(report["parameters"]), "공동 대표 후보")
    print(f"공동 설정 {len(grid)}개, 두 번의 4분할 적합 {report['fold_fits']:,}회, "
          f"양쪽 진행 기준 충족 {len(eligible)}개, 대표 {winner}번")


def main():
    for name, verify in (("first", first), ("second", second), ("joint",joint)):
        path = RESULTS/(name+".tsv.gz")
        digest = hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()
        require(digest==TABLE_SHA[name], "개발 중단점과 대조한 탐색표 SHA-256 불일치")
        verify(path, json.loads((RESULTS/(name+".json")).read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
