"""차분 배포자가 올린 고정 Git 버전에서 개발 MD5에 해당하는 작은 차분만 읽는다."""

import argparse
import csv
import hashlib
import io
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from zipfile import ZipFile

from recover import REPO, split_keys, store

OWNER = "darksabun/darksabun.github.io"
REV = "8e7f5e49207ee49326c0d3dc75a246506bffb48e"
BASE = f"https://raw.githubusercontent.com/{OWNER}/{REV}/"


def download(url, cache, size, sha):
    if cache.is_file():
        b = cache.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=25) as r:
            b = r.read(size + 1)
    digest = hashlib.sha1(f"blob {len(b)}\0".encode() + b).hexdigest()
    if len(b) != size or digest != sha:
        raise ValueError("Git blob 불일치")
    store(b, cache)
    return b


def run(prepared, root, heldout_missing=False):
    dev, external = split_keys(prepared)
    if heldout_missing:
        attempts = (root / "viewer-external.jsonl").read_text().splitlines()
        requested = {
            r["md5"] for line in attempts if (r := json.loads(line))["status"] != "ok"
        } & external
    else:
        requested = dev
    folder = root / ("external" if heldout_missing else "charts")
    output = root / (
        "publisher-external-provenance.tsv"
        if heldout_missing
        else "publisher-provenance.tsv"
    )

    cache = root / "publisher"
    cache.mkdir(exist_ok=True)
    tree_url = f"https://api.github.com/repos/{OWNER}/git/trees/{REV}?recursive=1"
    tree = root / "darksabun-tree.json"
    if not tree.is_file():
        with urllib.request.urlopen(tree_url, timeout=20) as r:
            store(r.read(), tree)
    listing = json.loads(tree.read_text())
    if listing["truncated"]:
        raise ValueError("불완전한 Git 트리")
    blobs = {r["path"]: r for r in listing["tree"] if r["type"] == "blob"}

    def get(path):
        r = blobs[path]
        u = BASE + urllib.parse.quote(path)
        return u, download(u, cache / r["sha"], r["size"], r["sha"])

    wanted = {}
    for path in sorted(blobs):
        if not (
            path.endswith("/data.json")
            and path.startswith(("docs/event/", "docs/clubDS/event/"))
        ):
            continue
        index, raw = get(path)
        for row in json.loads(raw.decode("utf-8-sig")):
            key = row.get("md5")
            if key not in requested:
                continue
            url = urllib.parse.urlsplit(row.get("url_diff", ""))
            if url.hostname not in (
                "darksabun.club",
                "darksabun.github.io",
                "www.darksabun.club",
            ):
                continue
            member = "docs" + urllib.parse.unquote(url.path)
            if (
                member in blobs
                and member.lower().endswith(".zip")
                and blobs[member]["size"] <= 200_000
            ):
                wanted.setdefault(member, []).append((key, index, row["url_diff"]))
    found = {}
    for member, targets in sorted(wanted.items()):
        official, b = get(member)
        with ZipFile(io.BytesIO(b)) as pack:
            matching = {k: (index, linked) for k, index, linked in targets}
            for f in pack.infolist():
                if (
                    Path(f.filename).suffix.lower() not in {".bms", ".bme", ".bml"}
                    or f.file_size > 16_000_000
                ):
                    continue
                chart = pack.read(f)
                md = hashlib.md5(chart).hexdigest()
                if md in matching:
                    store(chart, folder / (md + ".bms"))
                    found[md] = (
                        md,
                        *matching[md],
                        official,
                        f.filename,
                        hashlib.sha256(chart).hexdigest(),
                    )
    with output.open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            ("md5", "index", "publisher_link", "pinned_archive", "member", "raw_sha256")
        )
        w.writerows(found[k] for k in sorted(found))
    print("small linked archives", len(wanted), "verified charts", len(found))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("private_root", type=Path)
    p.add_argument("--heldout-missing", action="store_true")
    a = p.parse_args()
    root = a.private_root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    run(a.prepared, root, a.heldout_missing)
