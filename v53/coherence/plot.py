"""Render aggregate-only audit figures; no individual targets or fitted model.

Run: python -B v53/coherence/plot.py
"""
from pathlib import Path
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

HERE = Path(__file__).resolve().parent
FONT = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
if FONT.exists():
    font_manager.fontManager.addfont(str(FONT))
    plt.rcParams["font.family"] = font_manager.FontProperties(fname=FONT).get_name()
plt.rcParams.update({"axes.unicode_minus": False, "font.size": 11,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": "#f7f9fc", "axes.facecolor": "white",
                     "axes.labelcolor": "#253149", "text.color": "#253149"})

catalog_path = HERE / "catalog/plot-data.json"
evidence_path = HERE / "evidence/summary.json"
catalog = json.loads(catalog_path.read_text())
evidence = json.loads(evidence_path.read_text())
colors = {"EASY": "#007d88", "HARD": "#ae4c26"}
bands = ["1_to_below3", "3_to_below5", "5_to_below10", "10_to_below15",
         "15_to_below20", "20_to_below23", "23_to_below24", "24_to_below25",
         "25_to_below26", "26_to_below28"]
labels = ["1–3", "3–5", "5–10", "10–15", "15–20", "20–23", "23–24", "24–25", "25–26", "26–28"]
fig, (a, b) = plt.subplots(2, 1, figsize=(13.7, 10.6), gridspec_kw={"height_ratios": [1.1, 1]})
fig.subplots_adjust(left=.075, right=.975, top=.87, bottom=.18, hspace=.49)
fig.suptitle("레이더 눈금과 클리어 난도: 경향과 오차", x=.075, y=.97,
             ha="left", fontsize=23, weight="bold")
fig.text(.075, .925, "S 보존 자료의 재집계 · 공개 참조는 이미 학습·평가에 사용된 자료 · 새 독립 인간 평가 아님",
         fontsize=11.5, color="#59667c")

x = np.arange(len(bands))
for lamp in ("EASY", "HARD"):
    rows = [catalog["bands"][lamp]["published_reference"][k] for k in bands]
    assert all(r["charts"] > 0 for r in rows)
    median, lo, hi = [np.array([r["peak8"][q] for r in rows]) for q in ("median", "q10", "q90")]
    a.fill_between(x, lo, hi, color=colors[lamp], alpha=.12)
    a.plot(x, median, "o-", color=colors[lamp], lw=2.2, ms=5, label=f"공개 {lamp}로 묶은 최고축 중앙값")
    for k in (1, 6):
        a.annotate(f"{median[k]:.1f}", (x[k], median[k]), xytext=(0, 11 if lamp == "EASY" else -20),
                   textcoords="offset points", ha="center", fontsize=10.5, color=colors[lamp], weight="bold")
a.set_title("① 레이더 분포: 기준으로 삼는 램프가 달라지면 눈금도 다르게 보인다", loc="left", pad=14, fontsize=14)
a.set_xticks(x, labels)
a.set_ylabel("8축 중 최고점")
a.set_xlabel("공개 리커맨드 구간 [하한, 상한) · 음영은 채보 분포의 10–90%")
a.set_ylim(0, 1420)
a.set_xlim(-.3, len(x)-.7)
a.grid(axis="y", alpha=.18)
a.legend(loc="upper left", frameon=False, fontsize=10)
a.text(.99, .035, "두 선은 구간별 채보 집합이 다름\n학습 자료 포함: 독립 정확도 지표가 아님",
       transform=a.transAxes, ha="right", fontsize=9.5, color="#59667c")

ebands = ["1_to_below_3", "3_to_below_6", "6_to_below_15", "15_to_below_24",
          "24_to_below_25", "25_to_below_26", "26_through_28"]
elabels = ["1–3", "3–6", "6–15", "15–24", "24–25", "25–26", "26–28 포함"]
x = np.arange(len(ebands))
for lamp, offset in (("EASY", -.19), ("HARD", .19)):
    rows = [evidence["outside_reference_bands"][lamp.lower()][k] for k in ebands]
    vals = [r["mae"] for r in rows]
    bars = b.bar(x+offset, vals, width=.34, color=colors[lamp], label=lamp, zorder=3)
    for bar, r in zip(bars, rows):
        b.text(bar.get_x()+bar.get_width()/2, bar.get_height()+.035,
               f"{r['mae']:.2f}\nn={r['n']}", ha="center", va="bottom", fontsize=9.1)
b.hlines(.30, -.48, 4.48, color="#5a6575", linestyle="--", linewidth=1.5, zorder=4)
b.hlines(.20, 4.52, 6.48, color="#5a6575", linestyle="--", linewidth=1.5, zorder=4)
b.text(.02, .97, "개별 허용오차: 25 미만 0.30 미만 / 25–28은 0.20 미만", transform=b.transAxes,
       fontsize=10, va="top", color="#59667c")
b.set_title("② 적합 제외 곡군의 EASY/HARD: 대부분 구간에서 허용오차보다 큰 평균오차", loc="left", pad=14, fontsize=14)
b.set_xticks(x, elabels)
b.set_ylabel("평균절대오차 (리커맨드 별)")
b.set_xlabel("공개 참조 구간 · n은 해당 램프에 공개 참조가 있는 차분 수")
b.set_ylim(0, 1.75)
b.set_xlim(-.5, len(x)-.5)
b.grid(axis="y", alpha=.18, zorder=0)
b.legend(loc="upper right", frameon=False, fontsize=10, ncol=2)
fig.text(.075, .045,
         "하단은 이미 반복 열람한 적합 제외 자료의 재평가. 점선은 개별 오차 기준이며 평균의 합격선이 아님.\n"
         "EASY/HARD 모두 기준 이내: 23/255개. 28 초과의 적합 제외 공개 참조는 없고, 26–28 EASY는 2개뿐.",
         fontsize=10, color="#59667c", linespacing=1.6)

out = HERE / "radar-clear-audit.png"
fig.savefig(out, dpi=150, metadata={"Title": "Radar and clear-difficulty coherence audit", "Software": "Matplotlib"})
plt.close(fig)
manifest = {"source_sha256": {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in (catalog_path, evidence_path, Path(__file__))},
            "output": out.name, "output_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
            "individual_rows_published": False, "new_fits": 0}
(HERE / "figure.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n")
print(json.dumps({"figure": str(out), "bytes": out.stat().st_size, "sha256": manifest["output_sha256"]}))
