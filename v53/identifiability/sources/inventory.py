"""원본 전체의 MD5·SHA-256·출처와 분할을 대조한다. 표준 출력에는 집계만 표시한다."""

import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

from recover import REPO, split_keys


def verify(prepared, root):
    ids = split_keys(prepared)
    if ids[0] & ids[1] or tuple(map(len, ids)) != (2027, 808):
        raise ValueError("기존 분할이 바뀌었습니다.")
    origins = defaultdict(set)
    for name in ("viewer.jsonl", "viewer-external.jsonl"):
        path = root / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            r = json.loads(line)
            if r["status"] == "ok":
                origins[r["md5"]].add(r["sha256"])
    for name in ("archive", "publisher", "publisher-external", "author"):
        path = root / (name + "-provenance.tsv")
        if path.exists():
            with path.open() as f:
                for r in csv.DictReader(f, delimiter="\t"):
                    origins[r["md5"]].add(r["raw_sha256"])
    counts = {}
    for folder, allowed in zip(("charts", "external"), ids, strict=True):
        actual = sorted((root / folder).glob("*.bms"))
        if {p.stem for p in actual} - allowed:
            raise ValueError("분할 밖의 원본 " + folder)
        digest = hashlib.sha256()
        size = 0
        with (root / (folder + "-SHA256SUMS")).open("w") as manifest:
            for p in actual:
                b = p.read_bytes()
                sha = hashlib.sha256(b).hexdigest()
                if hashlib.md5(b).hexdigest() != p.stem or origins[p.stem] != {sha}:
                    raise ValueError("원본 해시·출처 불일치 " + p.stem)
                line = sha + "  " + folder + "/" + p.name + "\n"
                manifest.write(line)
                digest.update(line.encode())
                size += len(b)
        counts[folder] = {
            "requested": len(allowed),
            "md5_verified": len(actual),
            "missing": len(allowed) - len(actual),
            "bytes": size,
            "sha256_of_sha256sums": digest.hexdigest(),
        }
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("private_root", type=Path)
    p.add_argument("--require-complete", action="store_true")
    a = p.parse_args()
    root = a.private_root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    result = verify(a.prepared, root)
    print(json.dumps(result, indent=2))
    if a.require_complete and any(r["missing"] for r in result.values()):
        raise SystemExit("복구하지 못한 차분이 있습니다.")
