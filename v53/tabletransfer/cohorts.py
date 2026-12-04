"""표·등급별 공개 난도와 BEST, S 예측을 MD5 단위로 각각 집계한다."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
V53 = HERE.parent
TABLES = ("satellite", "stella", "insane", "overjoy")
GAUGES = ("easy", "hard", "gap")
STATS = ("count", "mean", "variance", "min", "p10", "q1", "median", "q3", "p90", "max")
# 원본 출처 및 열 의미는 v53/risk/input_tables.py와 v53/fingering/catalog.py에 명시되어 있다.
SUPPORT = V53 / "risk/results/chart-support.tsv.gz"
RULES = V53 / "risk/results/chart-inputs.tsv.gz"
CATALOG = V53 / "fingering/results/charts-v53s.tsv.gz"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def numeric(value):
    return float(value) if value not in (None, "", "NA") else math.nan


def measures(easy, hard):
    return easy, hard, hard - easy


def stats(values):
    x = np.array([v for v in values if math.isfinite(v)], dtype=float)
    if not len(x):
        return [0, *([None] * (len(STATS) - 1))]
    return [len(x), x.mean(), (x.var(ddof=1) if len(x) > 1 else None),
            *np.quantile(x, [0, .1, .25, .5, .75, .9, 1])]


def rank_correlation(x, y):
    def midranks(values):
        _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
        return (np.cumsum(counts) - (counts+1)/2)[inverse]
    if len(x) < 5 or len(set(x)) < 2 or len(set(y)) < 2:
        return None
    return np.corrcoef(midranks(x), midranks(y))[0,1]


def write(path, header, rows):
    with path.open("w", encoding="utf8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        for row in rows:
            w.writerow(["" if x is None else f"{x:.5f}" if isinstance(x, float) else x for x in row])


def distributions(table_dir):
    by_grade = defaultdict(set)
    versions = {}
    for name in TABLES:
        path = table_dir / (name + ".json")
        rows = json.loads(path.read_text(encoding="utf-8-sig"))
        versions[name] = sha(path)
        for row in rows:
            key = str(row["md5"]).lower()
            if len(key) != 32 or any(c not in "0123456789abcdef" for c in key):
                raise ValueError(f"표 {name}에 유효하지 않은 MD5가 있습니다")
            by_grade[name, str(row["level"]).strip()].add(key)
    return by_grade, versions


def ordered_grades(by_grade):
    def sort_key(item):
        name, level = item
        return TABLES.index(name), (0, int(level)) if level.isdecimal() else (1, level)
    return sorted(by_grade, key=sort_key)


def public_support(allow):
    walkure, best = {}, {}
    with gzip.open(SUPPORT, "rt") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            key = row["md5"]
            if key not in allow:
                continue
            walkure[key] = measures(numeric(row["walkure_easy"]), numeric(row["walkure_hard"]))
            best[key] = tuple(int(row[k]) for k in ("observed_players", "observed_at_least_easy", "observed_at_least_hard"))
    return walkure, best


def estimates(native):
    # v47/install.py는 원시 gaugePath 플래그를 세 비트 왼쪽으로 이동한다.
    # 차분 입력표 bit 0(TOTAL<50)이 선곡/네이티브의 Sections.gaugeFlags bit 3이다.
    with gzip.open(RULES, "rt") as f:
        locked = {r["md5"] for r in csv.DictReader(f, delimiter="\t") if int(float(r["gauge_flags"])) & 1}
    with gzip.open(CATALOG, "rt") as f:
        old = {r[0]: measures(math.nan if r[0] in locked else float(r[13]), float(r[12]))
               for r in csv.reader(f, delimiter="\t")}
    fresh = {}
    native_sha = None
    if native:
        # 추출기가 파일을 원자적으로 교체하는 동안에도 같은 스냅샷을 해시하고 읽는다.
        snapshot = native.read_bytes()
        native_sha = hashlib.sha256(snapshot).hexdigest()
        with io.TextIOWrapper(io.BytesIO(snapshot)) as f:
            for r in csv.DictReader(f, delimiter="\t"):
                key = r["md5"]
                if key in fresh:
                    raise ValueError("원본 S 결과에 중복 차분이 있습니다")
                easy = float(r["s_easy"]) if int(float(r["gauge_easy_available"])) else math.nan
                fresh[key] = measures(easy, float(r["s_hard"]))
    return old, fresh, native_sha


def close_pairs(members, official, families):
    # 공개값은 0.01 단위다. 원곡군이 다른 차분 쌍만 세며 같은 차분이 여러 쌍에 쓰일 수 있다.
    rows = sorted((round(v[0]*100), round(v[1]*100), k) for k in members
                  if (v := official.get(k)) is not None and math.isfinite(v[2]))
    counts = {"equal": [], "within_0.20": []}
    touched = {rule: set() for rule in counts}
    for i, (e1, h1, k1) in enumerate(rows):
        for j in range(i+1, len(rows)):
            e2, h2, k2 = rows[j]
            if e2-e1 > 20:
                break
            if families[k1] == families[k2]:
                continue
            for rule in (("equal", "within_0.20") if e2 == e1 else ("within_0.20",)):
                counts[rule].append(abs(h2-h1)*.01)
                touched[rule].update((k1, k2))
    for rule, diffs in counts.items():
        yield [rule, len(touched[rule]), *stats(diffs), sum(d >= 1 for d in diffs), sum(d >= 2 for d in diffs)]


def summarize(tables, prepared, native, out, splits):
    by_grade, versions = distributions(tables)
    for path, digest in ((SUPPORT,"e198d18588c658e7d4dfe1085210be4b094fc81fb58329ecb9e63b73bc3b1ed9"),
                         (CATALOG,"f1c36369f1117103ab6ef5fc759424a670afb4b4ad3255b5714ab2c2a1d819f7"),
                         (RULES,"309b055827b7f8e638d291acb4fbd57142609b377fbfda7f52ec66be1fc519d1")):
        if sha(path) != digest:
            raise ValueError(f"보관된 {path.name}의 SHA-256이 다릅니다")
    with np.load(prepared/"s_inputs.npz", allow_pickle=False) as meta:
        ids, family = meta["md"], meta["family"]
        allowed = meta["dev"] & (meta["fold"] != 4)
        development = set(ids[allowed])
        families = dict(zip(ids[allowed], family[allowed]))
        timed = set(ids)
    if (len(development), len(set(families.values())), len(timed)) != (1640,1128,2835):
        raise ValueError("기존 개발/시계 범위와 다릅니다")
    # 새 표에서 알려진 별칭·원곡 연결로 과거 개발 차분이 보호 원곡군에 편입되면 먼저 뺀다.
    with splits.open() as f:
        families = {r["md5"]:r["family"] for r in csv.DictReader(f,delimiter="\t")
                    if r["md5"] in development and r["role"]=="historical_train"}
    development = set(families)
    if not development:
        raise ValueError("신규 원곡군 분할과 겹치는 개발 차분이 없습니다")
    official, best = public_support(development)
    path = prepared / "entries.json"
    if sha(path) != "d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7":
        raise ValueError("고정 Walkure 스냅샷이 다릅니다")
    public_ids = {r["md5"] for r in json.loads(path.read_bytes()) if r["entryType"]=="chart"}
    old, fresh, native_sha = estimates(native)
    # 두 경로는 각각 원래 카탈로그의 소수 2자리 표시값과 재생된 원본의 반올림 전 추정값이다.
    sources = {"walkure_dev": official, "S_catalog_timed": {k:old[k] for k in timed},
               "S_catalog_legacy_only": {k:v for k,v in old.items() if k not in timed}}
    if native:
        sources["S_native"] = fresh
        sources["S_native_new_to_catalog"] = {k:v for k,v in fresh.items() if k not in old}
    summ, lamp, pairs, thresholds = [], [], [], []
    for name in TABLES:
        grouped = [members for (table, _),members in by_grade.items() if table==name]
        by_grade[name, "ALL"] = set.union(*grouped)
    grades = ordered_grades(by_grade)
    for name, level in grades:
        members = by_grade[name, level]
        entry_matches = len(members & public_ids)
        for source, data in sources.items():
            eligible = len(development & members) if source=="walkure_dev" else len(members)
            shared = [data[k] for k in sorted(members & data.keys())]
            for j, gauge in enumerate(GAUGES):
                summ.append([name,level,source,gauge,len(members),entry_matches,eligible,*stats(row[j] for row in shared)])
        observed = sorted(k for k in members & best.keys() if best[k][0])
        support = [best[k] for k in observed]
        for j, gauge in enumerate(GAUGES[:2], start=1):
            cells = [None] * 6
            if len(support)>=5:
                n = sum(r[0] for r in support)
                wins = sum(r[j] for r in support)
                rates = [r[j]/r[0] for r in support]
                cells = [n, wins, wins/n, *np.quantile(rates,[.25,.5,.75])]
            shared = [k for k in observed if math.isfinite(official[k][j-1])]
            public = [official[k][j-1] for k in shared]
            rates = [best[k][j]/best[k][0] for k in shared]
            lamp.append([name,level,gauge,len(members),len(members & development),len(support),*cells,
                         len(shared),rank_correlation(public,rates)])
        for row in close_pairs(members,official,families):
            pairs.append([name,level,*row])
    for row in close_pairs(development,official,families):
        pairs.append(["development","all",*row])
    for level in ("11","12"):
        members = by_grade["stella",level]
        for source,data in sources.items():
            for j,gauge in enumerate(GAUGES[:2]):
                known = {k:data[k][j] for k in members & data.keys() if math.isfinite(data[k][j])}
                below = {k for k,v in known.items() if v<=25.5}
                # S 추정이 낮은 차분에서 실제 공개값의 존재·일치 여부도 따로 확인한다.
                linked = [official[k][j] for k in below & official.keys() if math.isfinite(official[k][j])]
                thresholds.append([level,source,gauge,len(members),len(known),len(below),
                                   (min(known.values()) if known else None),(max(known.values()) if known else None),
                                   len(members & public_ids),len(below & public_ids),len(linked),sum(v<=25.5 for v in linked)])
    out.mkdir(exist_ok=True,parents=True)
    write(out/"cohort-distribution.tsv",["table","level","source","gauge","table_charts","walkure_entry_md5_anywhere","eligible",*STATS],summ)
    write(out/"cohort-best.tsv",["table","level","lamp","table_charts","develop_charts","charts_with_best","best_rows",
                                  "at_least_lamp","best_row_pass_rate","chart_pass_q1","chart_pass_median","chart_pass_q3",
                                  "charts_with_best_and_public","spearman_star_vs_best_rate"],lamp)
    write(out/"cohort-close-easy.tsv",["table","level","easy_difference","unique_charts",*STATS,
                                      "abs_hard_at_least_1","abs_hard_at_least_2"],pairs)
    write(out/"cohort-stella-top.tsv",["level","source","gauge","table_charts","known","at_or_below_25_5","min","max",
                                       "walkure_entry_md5_anywhere","low_with_walkure_entry_anywhere",
                                       "low_with_public_value_dev","low_public_confirmed_dev"],thresholds)
    return {"table_sha256":versions,"native":native_sha,"native_rows":len(fresh),
            "split_sha256":sha(splits),"dev_charts":len(development),"dev_families":len(set(families.values())),
            "dev_public":[sum(math.isfinite(x[j]) for x in official.values()) for j in range(2)],
            "walkure_scope":"retained_historical_train","best_scope":"retained_historical_train"}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("tables","prepared","out"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--native",type=Path)
    parser.add_argument("--splits",type=Path,help="새 보호 원곡군 분할(기본 tables/../splits.tsv)")
    args=parser.parse_args()
    split_path = args.splits or args.tables.parent / "splits.tsv"
    report = summarize(args.tables, args.prepared, args.native, args.out, split_path)
    print(json.dumps(report, ensure_ascii=False, indent=2))
