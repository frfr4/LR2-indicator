"""기존 난이도표에 명시된 차분 단독 배포 주소의 현재 바이트를 확인한다."""

import argparse
import csv
import hashlib
import io
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from publisher import BASE, download
from recover import REPO, development, store

TABLES = ("insane1", "old-insane2", "old-overjoy", "renda", "suzukaze-only")
CHARTS = (".bms", ".bme", ".bml")
# 예비 조회에서 차분 파일이나 소형 차분 ZIP의 응답이 확인된 배포처.
HOSTS = ("www.dropbox.com", "dl.dropboxusercontent.com", "swamelo.web.fc2.com")


def run(prepared, root):
    keys = development(prepared)
    tree = json.loads((root / "darksabun-tree.json").read_text())["tree"]
    tree = {r["path"]: r for r in tree if r["type"] == "blob"}
    targets = {}
    for table in TABLES:
        path = f"docs/table/archive/{table}/data.json"
        blob = tree[path]
        archive = download(
            BASE + path, root / "publisher" / blob["sha"], blob["size"], blob["sha"]
        )
        for row in json.loads(archive.decode("utf-8-sig")):
            md = row.get("md5")
            if md not in keys:
                continue
            original = row.get("url_diff") or ""
            url = urllib.parse.urlsplit(original)
            if url.hostname not in HOSTS or not url.path.lower().endswith(
                (*CHARTS, ".zip")
            ):
                continue
            query = "dl=1" if url.hostname == "www.dropbox.com" else url.query
            u = urllib.parse.urlunsplit(
                (
                    "https",
                    url.hostname,
                    urllib.parse.quote(urllib.parse.unquote(url.path)),
                    query,
                    "",
                )
            )
            targets[(u, md)] = (BASE + path, original)
    results = {}
    log = root / "author-attempts.tsv"
    with log.open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(("md5", "url", "status"))
        for (url, md), (index, original) in sorted(targets.items()):
            zipped = urllib.parse.urlsplit(url).path.lower().endswith(".zip")
            limit = 200_000 if zipped else 1_000_000
            try:
                with urllib.request.urlopen(url, timeout=10) as response:
                    data = response.read(limit + 1)
                if len(data) > limit:
                    w.writerow((md, url, "size_limit"))
                    continue
                members = [("", data)] if not zipped else []
                if zipped:
                    with ZipFile(io.BytesIO(data)) as z:
                        for item in z.infolist():
                            if (
                                item.filename.lower().endswith(CHARTS)
                                and item.file_size < 4_000_000
                            ):
                                members.append((item.filename, z.read(item)))
                matches = [
                    (name, b) for name, b in members if hashlib.md5(b).hexdigest() == md
                ]
                if matches:
                    name, b = matches[0]
                    store(b, root / "charts" / (md + ".bms"))
                    results[md] = (
                        md,
                        index,
                        original,
                        url,
                        name,
                        hashlib.sha256(b).hexdigest(),
                    )
                w.writerow((md, url, "ok" if matches else "md5_mismatch"))
            except (urllib.error.URLError, OSError, BadZipFile) as err:
                w.writerow((md, url, str(err)))
    with (root / "author-provenance.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            ("md5", "index", "listed_link", "retrieved_url", "member", "raw_sha256")
        )
        w.writerows(results[k] for k in sorted(results))
    print("direct chart or small ZIP links", len(targets), "MD5 matches", len(results))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("private_root", type=Path)
    a = p.parse_args()
    root = a.private_root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    run(a.prepared, root)
