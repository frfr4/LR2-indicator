"""Render both human-review views from the frozen candidate list."""
import json
from collections import Counter
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
AXES = ("NOTES", "DELAY", "JACK", "CHORD", "SCRATCH")
BANDS = range(3, 27)
VIEWER = "https://bms-score-viewer.pages.dev/view?md5="


def cell(row):
    title = escape(row["title"], quote=False)
    for char in ("\\", "[", "]", "*", "_", "|", "~", "`"):
        title = title.replace(char, "\\" + char)
    grade = ("" if row["official"] else "추정 ") + f'{row["hard"]:.2f}'
    marker = "" if row["model_first"] else " †"
    return f'{row["id"]} [{title}]({VIEWER}{row["md5"]}) · {grade}{marker}'


def main():
    rows = json.loads((HERE / "candidates.json").read_text())
    counts = Counter((r["band"], r["axis"]) for r in rows)
    if (counts != {(b, a): 3 for b in BANDS for a in AXES}
            or len({r["id"] for r in rows}) != 360
            or len({r["md5"] for r in rows}) != 360):
        raise ValueError("Expected 360 distinct charts, three per band and axis.")
    official = sum(r["official"] for r in rows)
    lines = ["# 리커맨드 HARD 점수대별 레이더 주축 후보", "",
             f"각 점수대에 5축 × 3개, 전체 {len(rows)}차분이다. 곡명을 누르면 해당 차분의 채보가 열린다. "
             "숫자는 HARD 리커맨드이며 ★ 발광 난이도와 구별한다. "
             f"공식 HARD가 있는 {official}개는 원래 값을 적고 나머지 {len(rows)-official}개에는 ‘추정’을 붙였다.", "",
             "행은 판정 전의 예상 주축이다. NOTES는 Jumpstream·Handstream, DELAY는 Stream, JACK은 일반 Jack·JackSpeed, "
             "CHORD는 Chordjack, SCRATCH는 스크래치 동작을 가리킨다. †는 예상 주축이 연구 후보 D의 5축에서 2위인 경우다. "
             "전문표·유저 평가·4키 투영 또는 같은 점수대의 손동작 실측을 함께 보고 선정했다.", "",
             "예상을 가리고 판정하려면 [radar-review.html](radar-review.html)을 다운로드해 브라우저에서 연다. "
             "공동주축과 보조축은 각각 여러 개를 고를 수 있다. 채팅으로 적을 때도 같은 차분 ID를 쓰면 된다.", "",
             " · ".join(f"[{b}](#hard-{b:02d})" for b in BANDS)]
    for b in BANDS:
        lines.extend(["", f"## HARD {b:02d}", "",
                      "| 예상 주축 | 후보 1 | 후보 2 | 후보 3 |",
                      "|---|---|---|---|"])
        for axis in AXES:
            line = [axis] + [cell(r) for r in rows if (r["band"], r["axis"]) == (b, axis)]
            lines.append("| " + " | ".join(line) + " |")
    lines += ["", "## 재현", "",
              "선정에는 보존된 D 실측과 플레이어 수, 기존 전문표·평가·MinaCalc 투영을 사용했다. "
              "곡명 및 발광표 등급 보완에 사용한 [Walkure 스냅샷](https://github.com/naktazdim/walkure-offline/blob/3836d501cd05da8fd8fd4fdc1881b3115399c55b/assets/data/recommendation-model-entries.json)을 받은 뒤 아래 명령을 실행한다. "
              "선정 스크립트가 입력 SHA-256을 검사한다.", "",
              "```sh", "python v53/review/choose_charts.py /path/to/recommendation-model-entries.json",
              "python v53/review/render.py", "```", ""]
    (HERE / "README.md").write_text("\n".join(lines), encoding="utf8")
    data = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE / "review.template.html").read_text(encoding="utf8")
    (HERE / "radar-review.html").write_text(template.replace("{{CANDIDATES}}", data), encoding="utf8")


if __name__ == "__main__":
    main()
