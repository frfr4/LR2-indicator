"""고정한 개발·적합 제외 분할의 MD5로 공개 채보 원문을 조회해 비공개로 보존한다."""

import argparse
import base64
import concurrent.futures
import datetime
import fcntl
import hashlib
import json
import os
import re
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
URL = "https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="


def development(prepared):
    with np.load(prepared / "s_inputs.npz", allow_pickle=False) as source:
        select = source["dev"]
        assert select.shape == (2835,) and select.sum() == 2027
        keys = source["md"][select]
        families = source["family"][select]
        yy = source["Y"][select]
    valid = np.isfinite(yy).any(axis=1)
    return {
        str(k): (str(f), y) for k, f, y in zip(keys[valid], families[valid], yy[valid])
    }


def split_keys(prepared):
    with np.load(prepared / "s_inputs.npz", allow_pickle=False) as source:
        mask = source["dev"]
        md = source["md"]
        return set(md[mask]), set(md[~mask])


class Viewer:
    def __init__(self):
        self.lock = threading.Lock()
        self.next_at = 0.0
        self.paused = threading.Event()

    def read(self, key):
        url = URL + key
        for attempt in range(2):
            with self.lock:
                wait = self.next_at - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self.next_at = time.monotonic() + 0.35
            if self.paused.is_set():
                return "service_paused", None
            try:
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": "OpenLR2 research: private 7-key chart verification"
                    },
                )
                with urllib.request.urlopen(req, timeout=16) as r:
                    response = r.read(5_000_001)
                if len(response) > 5_000_000:
                    return "oversize", None
                obj = json.loads(response)
                if "data" not in obj or not isinstance(obj["data"], str):
                    return "no_data", None
                raw = base64.b64decode(obj["data"], validate=True)
                if hashlib.md5(raw).hexdigest() != key:
                    return "md5_mismatch", None
                return "ok", raw
            except urllib.error.HTTPError as error:
                if error.code == 429:
                    self.paused.set()
                    return "rate_limit", None
                if error.code in (400, 401, 403, 404, 410):
                    return f"http_{error.code}", None
                status = f"http_{error.code}"
            except (OSError, ValueError) as error:
                status = type(error).__name__
            if not attempt:
                time.sleep(0.6)
        return status, None


def store(raw, dest):
    if dest.exists():
        if dest.read_bytes() != raw:
            raise ValueError("기존 파일 불일치 " + str(dest))
        return
    with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=".part-") as part:
        part.write(raw)
        part.flush()
        try:
            os.link(part.name, dest)
        except FileExistsError:
            if dest.read_bytes() != raw:
                raise ValueError("동시 작성 파일 불일치 " + str(dest))


def run(prepared, root, scope):
    development_ids, heldout_ids = split_keys(prepared)
    if scope == "rated":
        keys = development(prepared)
    else:
        keys = development_ids if scope == "development" else heldout_ids
    charts = root / ("external" if scope == "heldout" else "charts")
    charts.mkdir(mode=0o700, exist_ok=True)
    assert all(re.fullmatch("[0-9a-f]{32}", k) for k in keys)
    # 중단 시 제목이나 난이도 순서로 앞부분만 확보되는 것을 피한다.
    ordered = sorted(
        keys, key=lambda k: hashlib.sha256(("OpenLR2-7k/" + k).encode()).digest()
    )
    log = root / ("viewer-external.jsonl" if scope == "heldout" else "viewer.jsonl")
    prior = set()
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            k = r["md5"]
            path = charts / (k + ".bms")
            if (
                r["status"] == "ok"
                and path.exists()
                and hashlib.sha256(path.read_bytes()).hexdigest() == r["sha256"]
            ):
                prior.add(k)
    for k in keys:
        path = charts / (k + ".bms")
        if (
            k not in prior
            and path.exists()
            and hashlib.md5(path.read_bytes()).hexdigest() == k
        ):
            prior.add(k)
    prior.intersection_update(keys)
    queue = [k for k in ordered if k not in prior]
    viewer = Viewer()
    with (
        concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool,
        log.open("a") as dst,
    ):
        active = {}
        pending = iter(queue)
        done = len(prior)

        def fill():
            while len(active) < 4 and not viewer.paused.is_set():
                k = next(pending, None)
                if k is None:
                    break
                active[pool.submit(viewer.read, k)] = k

        fill()
        while active:
            ready, _ = concurrent.futures.wait(
                active, return_when=concurrent.futures.FIRST_COMPLETED
            )
            for future in ready:
                k = active.pop(future)
                status, raw = future.result()
                row = {
                    "md5": k,
                    "status": status,
                    "url": URL + k,
                    "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat(),
                }
                if raw is not None:
                    store(raw, charts / (k + ".bms"))
                    row.update(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                dst.write(json.dumps(row) + "\n")
                dst.flush()
                done += 1
                if done % 100 == 0 or done == len(keys):
                    print("checked", done, "target", len(keys), flush=True)
            fill()
    if viewer.paused.is_set():
        raise SystemExit("HTTP 429로 조회를 중단했습니다.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("private_root", type=Path)
    parser.add_argument(
        "--scope", choices=["rated", "development", "heldout"], default="rated"
    )
    args = parser.parse_args()
    p = args.private_root.resolve()
    if p.is_relative_to(REPO):
        raise ValueError("개인 저장 공간을 지정하세요")
    os.umask(0o077)
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (p / ".recovery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(args.prepared.resolve(), p, args.scope)
