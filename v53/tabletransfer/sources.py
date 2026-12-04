"""발광·Overjoy·Satellite·Stella의 표 원문과 출처 및 SHA-256을 보존한다."""

import argparse
import collections
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "identifiability/sources")
)
from recover import REPO, store

OFFICIAL = {
    "satellite": "https://stellabms.xyz/sl/table.html",
    "stella": "https://stellabms.xyz/st/table.html",
    "overjoy": "https://rattoto10.jounin.jp/table_overjoy.html",
    "insane": "https://nekokan.dyndns.info/~lobsak/genocide/insane.html",
}
MIRROR = "https://raw.githubusercontent.com/darksabun/darksabun.github.io/8e7f5e49207ee49326c0d3dc75a246506bffb48e/docs/table/archive/insane1/data.json"


class Header(HTMLParser):
    def __init__(self):
        super().__init__()
        self.link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name", "").lower() == "bmstable":
            self.link = attrs["content"]


def tables(root):
    dest = root / "tables"
    dest.mkdir(exist_ok=True, parents=True)
    files = {}
    summary = {}

    def fetch(name, url):
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(request, timeout=25) as r:
            b = r.read(16_000_001)
            if len(b) > 16_000_000:
                raise ValueError("난이도표 파일 크기 초과")
            resolved = r.geturl()
        store(b, dest / name)
        files[name] = {
            "source": url,
            "resolved": resolved,
            "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat(),
            "bytes": len(b),
            "sha256": hashlib.sha256(b).hexdigest(),
        }
        return b

    for name, url in OFFICIAL.items():
        html = fetch(name + "-page.html", url)
        if name == "insane":
            data = fetch("insane-mirror.json", MIRROR)
            rows = json.loads(data.decode("utf-8-sig"))
            # 본가 페이지에서 심볼 숫자와 LR2 곡 식별자를 읽고 보관본과 전수 대조한다.
            pattern = r'\[\d+,\s*"(★(?:\d+|\?+))",\s*"(?:[^"\\]|\\.)*",\s*"(\d+)"'
            official = collections.Counter(
                (g[1:], i) for g, i in re.findall(pattern, html.decode("cp932"))
            )
            hashed = collections.Counter(
                (str(r["level"]), str(r["lr2_bmsid"])) for r in rows
            )
            if (
                not official
                or official != hashed
                or any(c != 1 for c in hashed.values())
            ):
                raise ValueError("발광 본가 등급·LR2 식별자와 보관본 불일치")
            store(data, dest / (name + ".json"))
            files[name + ".json"] = {
                **files["insane-mirror.json"],
                "official_membership_verified_by": "level and lr2_bmsid",
                "matched_rows": len(official),
            }
        else:
            parser = Header()
            parser.feed(html.decode("utf-8-sig", errors="replace"))
            if not parser.link:
                raise ValueError("bmstable 헤더 누락 " + name)
            header_url = urllib.parse.urljoin(url, parser.link)
            header = json.loads(
                fetch(name + "-header.json", header_url).decode("utf-8-sig")
            )
            data_url = urllib.parse.urljoin(header_url, header["data_url"])
            rows = json.loads(fetch(name + ".json", data_url).decode("utf-8-sig"))
        md = [r["md5"].lower() for r in rows]
        if not all(re.fullmatch(r"[a-f0-9]{32}", key) for key in md) or len(
            set(md)
        ) != len(rows):
            raise ValueError("표에 잘못된 MD5나 중복")
        summary[name] = {
            "symbol": {
                "satellite": "sl",
                "stella": "st",
                "insane": "★",
                "overjoy": "★★",
            }[name],
            "rows": len(rows),
            "levels": dict(
                sorted(collections.Counter(str(r["level"]) for r in rows).items())
            ),
        }
    return {
        "checked_utc": datetime.datetime.now(datetime.UTC).isoformat(),
        "files": files,
        "tables": summary,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--verify", type=Path, metavar="SNAPSHOT_MANIFEST")
    a = p.parse_args()
    root = a.root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    if a.verify:
        files = json.loads(a.verify.read_text())["files"]
        for name, r in files.items():
            raw = (root / "tables" / name).read_bytes()
            if len(raw) != r["bytes"] or hashlib.sha256(raw).hexdigest() != r["sha256"]:
                raise ValueError("공개 표 스냅샷 불일치 " + name)
        print(len(files), "표 스냅샷 파일 일치")
        raise SystemExit(0)
    meta = tables(root)
    # 재검증했을 때 기존 최초 수집 시점과 별도로 작성한다.
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%S%fZ")
    manifest = root / "tables" / ("sources-" + stamp + ".json")
    store((json.dumps(meta, ensure_ascii=False, indent=2) + "\n").encode(), manifest)
    print(manifest)
