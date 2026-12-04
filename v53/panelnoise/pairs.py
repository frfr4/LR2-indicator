"""개발 공개 차분의 공통 BEST 순서와 선수 반분 재현성. 표준 출력에는 집계만 쓴다."""
import argparse
import csv
import os
from pathlib import Path
import sys

for var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[var] = "1"
import numpy as np
from scipy.special import bdtr

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
sys.path.insert(0, str(V53 / "reliability/precision"))
from study import GAUGES, Cohort, read_dev_table
sys.path.insert(0, str(V53 / "pairloss"))
from evidence import counts, packed_records


def public_pairs(observations):
    ids, truth = read_dev_table()
    sel = np.isfinite(truth).any(axis=1)
    ids, truth = np.array(ids)[sel], truth[sel]
    if tuple(np.isfinite(truth).sum(axis=0)) != (991, 981):
        raise ValueError("개발 공개 기준곡 수가 달라졌습니다")
    cohort = Cohort()
    by_id = dict(zip(cohort.keys, cohort.family))
    family = np.array([by_id[k] for k in ids])
    a, b = np.triu_indices(len(ids), 1)
    keep = family[a] != family[b]
    a, b = a[keep], b[keep]
    packed = packed_records(ids, observations, np.ones(len(ids), dtype=bool))
    width = packed[0].shape[1] * 64
    # 익명 선수 번호의 고정 무작위 반분. 한 선수가 같은 쌍의 양쪽 패널에 들어갈 수 없다.
    selected = np.random.default_rng(531231).permutation(width) < width//2
    bits = np.packbits(selected).view(np.uint64)
    full = counts((a, b), packed)
    first = counts((a, b), [x & bits for x in packed])
    second = full - first
    for table in (first, second):
        if np.any(table < 0) or any(np.any(table[:, k]+table[:, k+1] > table[:, 0]) for k in (1, 3)):
            raise ValueError("공통·한쪽만 통과 건수가 일치하지 않습니다")
    return truth, a, b, full, first, second


def direction(table, j):
    shared, left, right = table[:, 0], table[:, 1+2*j], table[:, 2+2*j]
    return shared, left+right, left-right


def metrics(writer, truth, a, b, full, first, second):
    writer.writerow(["gauge", "public_abs_gap", "support", "pairs", "charts", "median_shared", "median_discord",
                     "median_discord_over_shared", "best_tie", "public_agree", "public_disagree",
                     "agree_per_nontied", "fraction_sign_test_below_0.05", "half_comparable",
                     "half_tied", "half_agree_per_nontied", "both_halves_against_public"])
    for j, gauge in enumerate(GAUGES):
        y = truth[:, j]
        ok = np.isfinite(y[a]) & np.isfinite(y[b])
        delta = np.rint(100*np.where(np.isfinite(y), y, 0.)).astype(int)
        if not np.allclose(delta[np.isfinite(y)]/100., y[np.isfinite(y)], atol=1e-12, rtol=0):
            raise ValueError("공개값 정밀도가 0.01별보다 높습니다")
        delta = delta[b] - delta[a]
        d = np.abs(delta)
        shared, discord, signed = direction(full, j)
        ca, na, da = direction(first, j)
        cb, nb, db = direction(second, j)
        comparable = (ca >= 50) & (cb >= 50) & (na >= 5) & (nb >= 5)
        directed = comparable & (da != 0) & (db != 0)
        sig = np.zeros(len(a), bool)
        nz = discord != 0
        sig[nz] = 2*bdtr((discord[nz]-abs(signed[nz]))//2, discord[nz], .5) < .05
        groups = {"all": ok, "0": ok & (d==0)}
        for lo, hi in [(0,20), (20,50), (50,100), (100,200), (200,np.inf)]:
            groups[f"({lo/100:g},{hi/100:g}]"] = ok & (lo<d) & (d<=hi)
        sizes = {"all": np.ones(len(a), bool), "threshold": (shared>=100)&(discord>=10),
                 "discord10_49": (shared>=100)&(discord>=10)&(discord<50),
                 "discord50_199": (shared>=100)&(discord>=50)&(discord<200),
                 "discord200_plus": (shared>=100)&(discord>=200)}
        for name, band in groups.items():
            for label, support in sizes.items():
                m = band & support
                if not m.any():
                    continue
                order = delta[m]*signed[m]
                agree = np.sum(order>0)
                disagree = np.sum(order<0)
                h = m & directed
                reverse = h & (da*delta < 0) & (db*delta < 0)
                joint = m & (shared>0)
                def ratio(numerator, denominator):
                    return f"{numerator/denominator:.5f}" if denominator else "NA"
                writer.writerow([gauge, name, label, m.sum(), len(np.union1d(a[m], b[m])),
                                 np.median(shared[m]), np.median(discord[m]),
                                 f"{np.median(discord[joint]/shared[joint]):.5f}" if joint.any() else "NA",
                                 np.sum(signed[m]==0), agree, disagree, ratio(agree, agree+disagree),
                                 ratio(sig[m].sum(), m.sum()), np.sum(m&comparable), np.sum(m&comparable&~directed),
                                 ratio(np.sum(da[h]*db[h]>0), h.sum()), reverse.sum()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observations", type=Path, required=True)
    args = parser.parse_args()
    metrics(csv.writer(sys.stdout, delimiter="\t", lineterminator="\n"), *public_pairs(args.observations))
