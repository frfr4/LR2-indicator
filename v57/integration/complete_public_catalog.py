"""Complete missing PUBLIC release originals while the full inventory runs.

Both readers use the same pinned public Git blob. This helper never reads the
private clock universe or labels. Its independent log preserves its execution;
the full inventory still accounts for every one of the 2,640 public entries.
"""
from __future__ import annotations

import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import time
import urllib.request

from restore_public_catalog import API, REPO, public_ids, sha


def main(args):
    ids, provenance = public_ids()
    destination = args.destination.resolve()
    if destination.is_relative_to(REPO):
        raise ValueError("Keep original bytes outside Git")
    destination.mkdir(parents=True, exist_ok=True)
    log = destination / "parallel-downloads.jsonl"
    if log.exists():
        raise FileExistsError("Preserve the existing parallel restoration log")
    # The preceding entries are already being fetched by the original reader.
    # This index is public-catalog order only and has no personal-data input.
    requested = ids[512:]
    source_sha = sha(Path(__file__).read_bytes())

    def one(md5):
        path = destination / (md5 + ".bms")
        if path.exists():
            raw = path.read_bytes()
            if hashlib.md5(raw).hexdigest() != md5:
                raise ValueError("Existing original checksum mismatch")
            return {"md5": md5, "ok": True, "reused": True, "sha256": sha(raw)}
        error = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(API + md5, headers={
                    "User-Agent": "OpenLR2 public release catalog verification"})
                with urllib.request.urlopen(req, timeout=25) as response:
                    packed = response.read(16_000_001)
                if len(packed) > 16_000_000:
                    raise ValueError("Oversized original response")
                raw = base64.b64decode(json.loads(packed)["data"], validate=True)
                if hashlib.md5(raw).hexdigest() != md5:
                    raise ValueError("Original MD5 mismatch")
                pending = path.with_suffix(".parallel-bms")
                pending.write_bytes(raw)
                pending.replace(path)
                return {"md5": md5, "ok": True, "reused": False, "sha256": sha(raw)}
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                time.sleep(0.25 * (attempt + 1))
        return {"md5": md5, "ok": False, "reason": error}

    rows = []
    start = time.monotonic()
    with log.open("w") as output, ThreadPoolExecutor(max_workers=12) as executor:
        tasks = {executor.submit(one, md5): md5 for md5 in requested}
        for task in as_completed(tasks):
            try:
                result = task.result()
            except Exception as exc:
                result = {"md5": tasks[task], "ok": False, "reason": str(exc)}
            rows.append(result)
            output.write(json.dumps(result, sort_keys=True) + "\n")
            output.flush()
            if len(rows) % 200 == 0 or len(rows) == len(requested):
                print(json.dumps({"completed": len(rows), "requested_public_tail": len(requested),
                                  "failed": sum(not r["ok"] for r in rows),
                                  "elapsed_seconds": round(time.monotonic() - start, 1)}), flush=True)
    report = {"provenance": provenance, "source_sha256": source_sha,
              "public_start_index": 512, "concurrent_reads": 12,
              "requested": len(requested), "successful": sum(r["ok"] for r in rows),
              "failed": sum(not r["ok"] for r in rows), "log_sha256": sha(log.read_bytes())}
    (destination / "parallel-completion.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    main(parser.parse_args())
