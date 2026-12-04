"""공개 난이도표의 SP7 원본을 MD5와 SHA-256으로 검증해 Git 밖에 저장한다."""

import argparse
import base64
import collections
import concurrent.futures
import csv
import datetime
import fcntl
import hashlib
import itertools
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent.parent / "identifiability/sources")
)
from recover import REPO, store

API = "https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="
TABLES = ("satellite", "stella", "insane", "overjoy")


def targets(tables):
    hashes = collections.defaultdict(set)
    levels = collections.defaultdict(list)
    priority = []
    for kind in TABLES:
        path = tables / (kind + ".json")
        if not path.exists():
            continue
        for r in json.loads(path.read_text(encoding="utf-8-sig")):
            md = (r.get("md5") or "").lower()
            if not re.fullmatch("[0-9a-f]{32}", md):
                continue
            sha = (r.get("sha256") or "").lower()
            if re.fullmatch("[a-f0-9]{64}", sha):
                hashes[md].add(sha)
            else:
                hashes[md]
            level = str(r["level"])
            levels[(kind, level)].append(md)
            if "日溜り" in r["title"] or (kind == "stella" and level in ("11", "12")):
                priority.append(md)
    for seq in levels.values():
        seq.sort(
            key=lambda k: hashlib.sha256(("table-transfer/" + k).encode()).digest()
        )
    balanced = (
        md for group in itertools.zip_longest(*levels.values()) for md in group if md
    )
    return hashes, list(dict.fromkeys(itertools.chain(priority, balanced)))


class Viewer:
    def __init__(self):
        self.lock = threading.Lock()
        self.next = 0.0
        self.paused = threading.Event()

    def read(self, md):
        for _ in range(2):
            with self.lock:
                time.sleep(max(0.0, self.next - time.monotonic()))
                self.next = time.monotonic() + 0.16
            if self.paused.is_set():
                return "paused", None
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(
                        API + md,
                        headers={"User-Agent": "OpenLR2 SP7 chart verification"},
                    ),
                    timeout=12,
                ) as f:
                    raw = f.read(16_000_001)
                if len(raw) > 16_000_000:
                    return "size_limit", None
                payload = json.loads(raw).get("data")
                if not isinstance(payload, str):
                    return "no_data", None
                b = base64.b64decode(payload, validate=True)
                if hashlib.md5(b).hexdigest() != md:
                    return "md5_mismatch", None
                return "ok", b
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    self.paused.set()
                status = "http_" + str(e.code)
                if e.code < 500:
                    return status, None
            except (OSError, ValueError) as e:
                status = type(e).__name__
        return status, None


def run(root, old, retry_missing):
    hashes, order = targets(root / "tables")
    charts = root / "charts"
    charts.mkdir(exist_ok=True)
    log = root / "chart-manifest.jsonl"
    origin = {}
    skip = set()
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            md = r["md5"]
            if r["status"] == "ok":
                origin[md] = r
            elif not retry_missing and r["status"] in (
                "http_404",
                "http_403",
                "no_data",
                "md5_mismatch",
                "table_sha_mismatch",
            ):
                skip.add(md)
    valid = set()
    for md, r in origin.items():
        path = charts / (md + ".bms")
        if (
            path.exists()
            and hashlib.sha256(path.read_bytes()).hexdigest() == r["sha256"]
        ):
            valid.add(md)
    with log.open("a") as dst:

        def save(md, status, b, source):
            r = {
                "md5": md,
                "source": source,
                "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat(),
                "status": status,
            }
            if b is not None:
                sha = hashlib.sha256(b).hexdigest()
                if hashlib.md5(b).hexdigest() != md:
                    raise ValueError("기존 입력 MD5 불일치")
                if hashes[md] and hashes[md] != {sha}:
                    r["status"] = "table_sha_mismatch"
                else:
                    store(b, charts / (md + ".bms"))
                    r.update(bytes=len(b), sha256=sha)
                    valid.add(md)
            dst.write(json.dumps(r) + "\n")
            dst.flush()

        for name in ("charts", "external"):
            for p in (old / name).glob("*.bms"):
                if p.stem in hashes and p.stem not in valid:
                    save(p.stem, "ok", p.read_bytes(), "prior-2835/" + name)
        # 공개 난도값을 읽지 않고, 독립 원곡군의 원본과 상단 검사를 우선 제공한다.
        split = root / "splits.tsv"
        if split.exists():
            with split.open() as source:
                fresh = {
                    r["md5"]
                    for r in csv.DictReader(source, delimiter="\t")
                    if r["role"] in ("new_holdout", "new_train")
                }
            order.sort(key=lambda k: k not in fresh)
        pending = [md for md in order if md not in valid and md not in skip]
        print(
            "tables",
            len(hashes),
            "existing",
            len(valid),
            "pending",
            len(pending),
            flush=True,
        )
        it = iter(pending)
        done = 0
        viewer = Viewer()
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            active = {}

            def fill():
                while (
                    len(active) < 6
                    and not viewer.paused.is_set()
                    and (md := next(it, None)) is not None
                ):
                    active[pool.submit(viewer.read, md)] = md

            fill()
            while active:
                ready, _ = concurrent.futures.wait(
                    active, return_when=concurrent.futures.FIRST_COMPLETED
                )
                for future in ready:
                    md = active.pop(future)
                    status, b = future.result()
                    save(md, status, b, API + md)
                    done += 1
                    if done % 200 == 0:
                        print(done, len(pending), "verified", len(valid), flush=True)
                fill()
        if viewer.paused.is_set():
            raise SystemExit("HTTP 429로 중단했습니다.")
        print("complete", len(valid), "of", len(hashes), flush=True)


def audit(root, old):
    hashes, _ = targets(root / "tables")
    old_ids = {
        p.stem for part in ("charts", "external") for p in (old / part).glob("*.bms")
    }
    origins = {}
    errors = {}
    for line in (root / "chart-manifest.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["status"] == "ok":
            if r["md5"] in origins and origins[r["md5"]]["sha256"] != r["sha256"]:
                raise ValueError("같은 MD5의 출처 SHA-256 충돌")
            origins[r["md5"]] = r
        else:
            errors[r["md5"]] = r["status"]
    existing = set()
    total = 0
    manifest = []
    for path in sorted((root / "charts").glob("*.bms")):
        md = path.stem
        b = path.read_bytes()
        digest = hashlib.sha256(b).hexdigest()
        if (
            md not in hashes
            or hashlib.md5(b).hexdigest() != md
            or origins[md]["sha256"] != digest
            or (hashes[md] and hashes[md] != {digest})
        ):
            raise ValueError("원본 또는 출처의 체크섬 불일치 " + md)
        existing.add(md)
        total += len(b)
        manifest.append(f"{digest}  charts/{path.name}\n")
    raw = "".join(manifest).encode()
    # 진행 중인 임시 결과의 체크섬 파일명도 별도로 만들어 완료본과 구분한다.
    file = (
        "chart-SHA256SUMS"
        if len(existing) == len(hashes)
        else f"chart-SHA256SUMS-{len(existing)}"
    )
    store(raw, root / file)
    by_table = {}
    for name in TABLES:
        rows = json.loads(
            (root / "tables" / (name + ".json")).read_text(encoding="utf-8-sig")
        )
        by_level = collections.defaultdict(set)
        for r in rows:
            by_level[str(r["level"])].add(r["md5"].lower())
        by_table[name] = {
            g: {
                "listed": len(keys),
                "verified": len(keys & existing),
                "prior_2835": len(keys & old_ids),
                "verified_outside_prior": len((keys - old_ids) & existing),
            }
            for g, keys in sorted(by_level.items())
        }
    return {
        "expected": len(hashes),
        "verified": len(existing),
        "prior_2835": len(existing & old_ids),
        "outside_prior_2835": len(existing - old_ids),
        "actual_bytes": total,
        "sha256_of_sorted_sha256sums": hashlib.sha256(raw).hexdigest(),
        "table_sha256_verified": sum(bool(hashes[md]) for md in existing),
        "missing_reasons": dict(
            collections.Counter(
                errors.get(k, "unattempted") for k in set(hashes) - existing
            )
        ),
        "by_table_level": by_table,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("previous_raw", type=Path)
    p.add_argument("--retry-missing", action="store_true")
    p.add_argument("--audit", action="store_true")
    a = p.parse_args()
    root = a.root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    with (root / ".collection.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if a.audit:
            print(json.dumps(audit(root, a.previous_raw), indent=2, ensure_ascii=False))
        else:
            run(root, a.previous_raw, a.retry_missing)
