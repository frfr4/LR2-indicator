"""공식 안내의 병합 셀과 현재 네 표의 동일 MD5 교집합을 등급별로 대조한다."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.current = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.current = []
        elif self.current is not None:
            if tag == "tr":
                self.current.append([])
            elif tag in ("td", "th"):
                self.cell = []
                self.span = int(dict(attrs).get("rowspan", 1))

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.current[-1].append(("".join(self.cell).strip(), self.span))
            self.cell = None
        if tag == "table" and self.current is not None:
            self.tables.append(self.current)
            self.current = None


def guide_rows(page):
    parser = Tables()
    parser.feed(page)
    relations = {}
    for table in parser.tables:
        first = table[0][0][0]
        if first not in ("Satellite (sl)", "Stella (st)"):
            continue
        name = "satellite" if first.startswith("Satellite") else "stella"
        # 한 st 단계가 둘 이상의 OJ 등급과 수직으로 겹치는 경계까지 보존.
        pending = [("", 0), ("", 0)]
        for row in table[1:]:
            cells = iter(row)
            for i, (value, remaining) in enumerate(pending):
                if remaining == 0:
                    pending[i] = next(cells, ("", 1))
            if next(cells, None) is not None:
                raise ValueError("공식 대응표 열 수 변경")
            grade = int(pending[0][0])
            value = pending[1][0]
            if re.match(r"^\d", value):
                value = ("★" if name == "satellite" else "★★") + value
            value = (value.replace("(通常)", "통상 ").replace("(発狂)", "발광 ")
                     .replace("上", "상").replace("中", "중").replace("下", "하"))
            match = relations.setdefault((name, grade), [])
            if value and value not in match:
                match.append(value)
            pending = [(v, n-1) for v, n in pending]
        if any(n for v, n in pending):
            raise ValueError("공식 대응표 병합 행 수 변경")
    if len(relations) != 26:
        raise ValueError("공식 두 표의 26단계가 필요합니다")
    return relations


def records(path):
    out = {}
    for row in json.loads(path.read_bytes()):
        key = row["md5"].lower()
        if not re.fullmatch(r"[0-9a-f]{32}", key) or key in out:
            raise ValueError(f"{path.name} MD5 오류 {key}")
        out[key] = str(row["level"])
    return out


def quantile(values, fraction):
    if not values:
        return ""
    where = (len(values)-1)*fraction
    lower = int(where)
    upper = min(lower+1, len(values)-1)
    return f"{values[lower]+(where-lower)*(values[upper]-values[lower]):g}"


def main(tables, out, fetch_guide):
    page = tables / "introduce.html"
    if fetch_guide and not page.exists():
        request = Request("https://stellabms.xyz/introduce", headers={"User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=30) as res:
            body = res.read()
        guide_rows(body.decode("utf8"))
        with page.open("xb") as f:
            f.write(body)
    guide = guide_rows(page.read_text(encoding="utf8"))
    data = {t: records(tables/(t+".json")) for t in ("satellite", "stella", "insane", "overjoy")}
    out.mkdir(parents=True, exist_ok=True)
    with (out/"crosswalk.tsv").open("w", newline="", encoding="utf8") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(["table", "grade", "total", "founding_guide", "reference", "matched",
                         "numeric", "p25", "median", "p75", "reference_grade_counts"])
        for (table, grade), ranges in sorted(guide.items()):
            keys = {k for k, g in data[table].items() if g == str(grade)}
            for name in ("insane", "overjoy"):
                hist = Counter(data[name][k] for k in keys.intersection(data[name]))
                values = sorted(int(g) for g,n in hist.items() if g.isdecimal() for _ in range(n))
                writer.writerow([table, grade, len(keys), " / ".join(ranges), name, sum(hist.values()),
                                 len(values), *(quantile(values,q) for q in (.25,.5,.75)),
                                 json.dumps(dict(sorted(hist.items())), separators=(",",":"))])
    canonical = json.dumps({f"{t}/{g}": v for (t,g),v in guide.items()}, sort_keys=True)
    print("공식 대응 26단계 SHA-256", hashlib.sha256(canonical.encode()).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("tables", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--fetch-guide", action="store_true")
    a = ap.parse_args()
    main(a.tables, a.out, a.fetch_guide)
