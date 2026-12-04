"""v53 실측 때 만든 열두 아카이브에서 개발 차분의 원본 바이트를 다시 검증한다."""

import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import urllib.request
from pathlib import Path
from zipfile import ZipFile

from recover import REPO, split_keys, store


def recover_archives(prepared, root):
    items = json.loads((REPO / "v53/recovery/manifest.json").read_text())["artifacts"]
    charts = root / "charts"
    charts.mkdir(exist_ok=True, parents=True)
    cache = root / "motion-archives"
    cache.mkdir(exist_ok=True)
    keys, external = split_keys(prepared)
    (root / "external").mkdir(exist_ok=True)
    matches = {}
    seen = set()
    downloaded = 0
    for item in sorted(items, key=lambda a: a["name"]):
        if not item["name"].startswith("v53-physical-"):
            continue
        path = cache / (str(item["id"]) + ".zip")
        url = (
            "https://api.github.com/repos/frfr4/LR2-indicator/actions/artifacts/"
            + str(item["id"])
            + "/zip"
        )
        if not path.exists():
            try:
                raw = subprocess.run(
                    ["gh", "api", url], check=True, capture_output=True
                ).stdout
            except (subprocess.CalledProcessError, FileNotFoundError):
                link = (
                    "https://nightly.link/frfr4/LR2-indicator/actions/artifacts/"
                    + str(item["id"])
                    + ".zip"
                )
                with urllib.request.urlopen(link, timeout=30) as response:
                    raw = response.read(item["size_in_bytes"] + 1)
        else:
            raw = path.read_bytes()
        if "sha256:" + hashlib.sha256(raw).hexdigest() != item["digest"]:
            raise ValueError("실측 ZIP SHA-256 불일치 " + str(item["id"]))
        store(raw, path)
        downloaded += len(raw)
        with (
            ZipFile(io.BytesIO(raw)) as outer,
            ZipFile(io.BytesIO(outer.read("replay-inputs.zip"))) as pack,
        ):
            for member in pack.infolist():
                key = Path(member.filename).stem
                bms = pack.read(member)
                if hashlib.md5(bms).hexdigest() != key:
                    raise ValueError("원본 MD5 불일치")
                seen.add(key)
                if key in keys or key in external:
                    folder = charts if key in keys else root / "external"
                    store(bms, folder / (key + ".bms"))
                    matches[key] = (
                        key,
                        url,
                        item["digest"],
                        member.filename,
                        hashlib.sha256(bms).hexdigest(),
                    )
    with (root / "archive-provenance.tsv").open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            ("md5", "artifact_url", "artifact_sha256", "nested_member", "raw_sha256")
        )
        w.writerows(matches[k] for k in sorted(matches))
    print(len(seen), len(matches), downloaded)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("private_root", type=Path)
    a = p.parse_args()
    root = a.private_root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    recover_archives(a.prepared.resolve(), root)
