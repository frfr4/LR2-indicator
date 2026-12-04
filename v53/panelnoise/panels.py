"""개발 원곡군에서 선수 비중복 반분으로 BEST 보조값의 재현성을 측정한다."""
import argparse
import csv
import hashlib
import os
import sys
import tempfile
from pathlib import Path

for thread_var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[thread_var] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "reliability/precision"))
from study import GAUGES, ability, borrowed, cache_path, read_inputs

MODES = ("random", "strength")
SEED = 531224


def measure(data, fold_id):
    truth, family, fold, slopes, levels, mapping, user, item, lamp = data
    test = fold == fold_id
    if set(family[test]) & set(family[~test]):
        raise ValueError("기준곡과 평가곡의 원곡군이 겹칩니다")
    skills = []
    for j in range(2):
        anchors = ~test & np.isfinite(truth[:, j])
        skills.append(ability(user, item, lamp >= 2+2*j, slopes, levels[:, j], anchors))
    use = test[item] & (skills[0][1][user] >= 8) & (skills[1][1][user] >= 8)
    user, item, lamp = user[use], item[use], lamp[use]
    # 각 차분 안에서 기록 수와 대상자는 고정하며, 두 게이지가 동일한 두 패널을 쓴다.
    tie = np.random.default_rng(SEED).permutation(len(skills[0][0]))[user]
    strength = (skills[0][0][user] + skills[1][0][user]) / 2
    result = np.full((2, 2, 2, 3, len(truth)), np.nan)  # 구성, 패널, 게이지, (값, 수, 지력)
    for mode in range(2):
        order = np.lexsort((tie, item)) if mode == 0 else np.lexsort((tie, strength, item))
        sorted_items = item[order]
        if np.any((np.diff(sorted_items) == 0) & (np.diff(user[order]) == 0)):
            raise ValueError("한 차분에 같은 선수의 BEST 기록이 두 번 들어왔습니다")
        blocks = np.split(order, np.flatnonzero(np.diff(sorted_items)) + 1)
        for side in range(2):
            pick = np.concatenate([b[:len(b)//2] if side == 0 else b[len(b)//2:] for b in blocks])
            u, i = user[pick], item[pick]
            for j, (theta, counts) in enumerate(skills):
                p, n, *_ = borrowed({"m": mapping}, u, i, lamp[pick] >= 2+2*j, test, theta, counts)
                sums = np.bincount(i, weights=theta[u], minlength=len(truth))
                means = np.divide(sums, n, out=np.full(len(n), np.nan), where=n > 0)
                result[mode, side, j] = [p, n, means]
    return result[..., test]


def summarize(out, truth, family, values):
    # 각 차분은 분할 한 곳에서 한 번 기여한다. 비공개 차분의 추정값은 집계만 기록한다.
    w = csv.writer(out, delimiter="\t", lineterminator="\n")
    w.writerow(["mode", "target", "reference", "group", "charts", "both_fit", "families_fit",
                "median_n_per_panel", "mean_strength_B_minus_A", "mean_B_minus_A", "mean_abs_A_B",
                "p90_abs_A_B", "bias_A", "bias_B", "mean_panel_MAE", "midpoint_MAE"])
    for j, name in enumerate((*GAUGES, "gap")):
        y = truth[:, j] if j < 2 else truth[:, 1] - truth[:, 0]
        p = values[:, :, j, 0] if j < 2 else values[:, :, 1, 0] - values[:, :, 0, 0]
        # 격차의 구성 차이는 두 게이지에서 사용한 지력의 개인별 평균을 나타낸다.
        skill = values[:, :, j, 2] if j < 2 else values[:, :, :, 2].mean(axis=2)
        group_level = truth[:, min(j, 1)]
        n = values[0, :, 0, 1].min(axis=0)
        success = np.isfinite(p).all(axis=1)
        for rated in (True, False):
            known = np.isfinite(y) == rated
            groups = {"all": known, "both_modes_fit": known & success.all(axis=0)}
            for lo, hi in [(0,60), (60,200), (200,500), (500,2000), (2000,np.inf)]:
                groups[f"panel_n_{lo}_{hi}"] = known & (n >= lo) & (n < hi)
            if rated:
                for label, mask in [("below4", group_level < 4), ("4_to_15", (group_level>=4)&(group_level<15)),
                                    ("15_to_25", (group_level>=15)&(group_level<25)),
                                    ("25_to_28", (group_level>=25)&(group_level<=28)), ("above28", group_level>28)]:
                    groups[label] = known & mask
            for group, base in groups.items():
                for m, mode in enumerate(MODES):
                    good = base & success[m]
                    size = int(good.sum())
                    metrics = [None]*9
                    if size >= 5:
                        a, b = p[m, 0, good], p[m, 1, good]
                        delta = b-a
                        metrics[:5] = [np.median(n[good]), np.mean(skill[m, 1, good] - skill[m, 0, good]),
                                       delta.mean(), np.abs(delta).mean(), np.quantile(np.abs(delta), .9)]
                        if rated:
                            target = y[good]
                            metrics[5:] = [(a-target).mean(), (b-target).mean(),
                                           (np.abs(a-target)+np.abs(b-target)).mean()/2,
                                           np.abs((a+b)/2-target).mean()]
                    w.writerow([mode, name, "public" if rated else "missing", group, int(base.sum()), size,
                                len(set(family[good])), *["NA" if v is None else f"{v:.5f}" for v in metrics]])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--inputs", type=Path, required=True)
    ap.add_argument("--scratch", type=Path, required=True)
    args = ap.parse_args()
    if args.scratch.resolve().is_relative_to(HERE.parents[1]):
        ap.error("개인 중간 계산은 Git 저장소 밖에 보관하세요")
    # 고정 SHA 검증과 개발 표본 수 검사는 read_inputs에서 수행한다.
    data = read_inputs(args.inputs)
    truth, family, fold = data[:3]
    private = cache_path(args.scratch) / hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    values = np.full((2, 2, 2, 3, len(truth)), np.nan)
    for k in range(5):
        path = private / f"panels-{k}.npz"
        if not path.exists():
            part = measure(data, k)
            with tempfile.NamedTemporaryFile(dir=private, delete=False) as f:
                np.savez_compressed(f, part=part)
            os.replace(f.name, path)
        with np.load(path, allow_pickle=False) as z:
            values[..., fold == k] = z["part"]
        print(f"개발 원곡군 분할 {k+1}/5 확인", file=sys.stderr, flush=True)
    summarize(sys.stdout, truth, family, values)


if __name__ == "__main__":
    main()
