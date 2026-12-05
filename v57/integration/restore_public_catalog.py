"""Fetch originals identified only by the already-public v54 release catalog.

The source is pinned to a Git blob verified through the public GitHub reader.
This deliberately has no private clock/list input. No labels, folds, player
records or private chart membership are read or sent to the score service.
Downloaded chart bytes remain outside the repository and must match the public
MD5 identity. Failed downloads remain in the full 2,640-row denominator.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import time
import urllib.request

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SOURCE = REPO / "v54/results/charts-v54.tsv.gz"
PUBLIC_COMMIT = "dd675043425a10b9043dff3efd4e3afbe07598f3"
PUBLIC_GIT_BLOB = "15bca41350475d178e738c8ba135ea5121ccd5d9"
PUBLIC_SHA256 = "3ba57f59da954858023ba4f152d6c4c40d6b23dfc51578751881a43bc54a136e"
API = "https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def public_ids() -> tuple[list[str], dict]:
    packed = SOURCE.read_bytes()
    blob = hashlib.sha1(b"blob " + str(len(packed)).encode() + b"\0" + packed).hexdigest()
    if blob != PUBLIC_GIT_BLOB or sha(packed) != PUBLIC_SHA256:
        raise ValueError("The input differs from the verified public catalog")
    raw = gzip.decompress(packed)
    rows = [line.split() for line in raw.decode("utf-8").splitlines()
            if line and not line.startswith("#")]
    ids = sorted(row[0] for row in rows)
    if len(rows) != 2640 or len(set(ids)) != 2640:
        raise ValueError("The public 2640-chart denominator changed")
    if any(len(row) != 15 or row[-1] != "timed" for row in rows):
        raise ValueError("Unexpected public catalog schema")
    if any(len(x) != 32 or any(c not in "0123456789abcdef" for c in x) for x in ids):
        raise ValueError("Invalid public chart identity")
    return ids, {
        "public_source": f"https://github.com/frfr4/LR2-indicator/blob/{PUBLIC_COMMIT}/v54/results/charts-v54.tsv.gz",
        "public_git_blob": blob,
        "public_file_sha256": sha(packed),
        "public_tsv_sha256": sha(raw),
        "requested_public_charts": len(ids),
        "private_clock_or_membership_files_read": 0,
        "player_records_or_labels_sent": 0,
        "destination": API,
    }


def main(args: argparse.Namespace) -> None:
    destination = args.destination.resolve()
    if destination.is_relative_to(REPO):
        raise ValueError("Original chart bytes must remain outside Git")
    ids, provenance = public_ids()
    if args.verify_only:
        print(json.dumps(provenance, sort_keys=True))
        return
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "public-source.json").write_text(json.dumps(provenance, indent=2) + "\n")

    def one(md5: str) -> dict:
        path = destination / (md5 + ".bms")
        candidates = [path, *(folder / (md5 + ".bms") for folder in args.reuse)]
        existing = next((p for p in candidates if p.is_file()), None)
        raw = existing.read_bytes() if existing else None
        error = None
        if raw is None:
            for attempt in range(3):
                try:
                    request = urllib.request.Request(API + md5, headers={
                        "User-Agent": "OpenLR2 public release catalog verification"})
                    with urllib.request.urlopen(request, timeout=25) as response:
                        packed = response.read(16_000_001)
                    if len(packed) > 16_000_000:
                        raise ValueError("Oversized original response")
                    raw = base64.b64decode(json.loads(packed)["data"], validate=True)
                    break
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
                    time.sleep(0.25 * (attempt + 1))
        if raw is None:
            return {"md5": md5, "ok": False, "reason": error}
        if hashlib.md5(raw).hexdigest() != md5:
            return {"md5": md5, "ok": False, "reason": "Original MD5 mismatch",
                    "received_sha256": sha(raw)}
        if existing != path:
            path.write_bytes(raw)
        return {"md5": md5, "ok": True, "path": str(path), "bytes": len(raw),
                "sha256": sha(raw), "reused": existing is not None}

    rows = []
    started = time.monotonic()
    with (destination / "downloads.jsonl").open("w") as log, ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = {pool.submit(one, md5): md5 for md5 in ids}
        for future in as_completed(tasks):
            try:
                result = future.result()
            except Exception as exc:
                result = {"md5": tasks[future], "ok": False,
                          "reason": f"{type(exc).__name__}: {exc}"}
            rows.append(result)
            log.write(json.dumps(result, sort_keys=True) + "\n")
            log.flush()
            if len(rows) % 100 == 0 or len(rows) == len(ids):
                print(json.dumps({"completed": len(rows), "public_total": len(ids),
                                  "failures": sum(not r["ok"] for r in rows),
                                  "elapsed_seconds": round(time.monotonic() - started, 1)}), flush=True)
    manifest = destination / "manifest.json"
    manifest.write_text(json.dumps({"provenance": provenance,
                                    "rows": sorted(rows, key=lambda r: r["md5"])}, indent=2) + "\n")
    report = {"schema": "v57-public-original-restoration-1", **provenance,
              "successful": sum(r["ok"] for r in rows),
              "failed": sum(not r["ok"] for r in rows),
              "manifest_sha256": sha(manifest.read_bytes()),
              "script_sha256": sha(Path(__file__).read_bytes()),
              "private_original_bytes_published": 0}
    (HERE / "public-original-restoration.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--reuse", type=Path, action="append", default=[])
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    parser.add_argument("--verify-only", action="store_true")
    main(parser.parse_args())
