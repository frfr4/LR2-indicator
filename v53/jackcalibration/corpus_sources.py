"""Retrieve pinned public JACK source snapshots used by corpus.py.

    python -B v53/jackcalibration/corpus_sources.py --root /PRIVATE/jackcalibration-20261205

The recorded source observation timestamps describe the frozen snapshot. Fresh
retrieval times are logged separately. A changed upstream hash fails closed;
there is no automatic new snapshot, chart selection, or original BMS download.
"""

import argparse
import datetime
import hashlib
import json
from pathlib import Path
import urllib.request

SOURCES = json.loads(r'''[
  {
    "id": "minijack",
    "page_url": "https://lets-go-time-hell.github.io/mini-jack/",
    "header_url": "https://lets-go-time-hell.github.io/mini-jack/header.json",
    "data_url": "https://script.google.com/macros/s/AKfycbzpiWj6cRm7sh9wYFvnWvILk5jXt2qPmVnQRuI0GrEbucICoU_pq-GsIRMszQMpwHdJxA/exec",
    "name": "連打絡み難易度表",
    "symbol": " ",
    "rows": 890,
    "sha256": "92ccb69376f79442ac987610394d4ee76e7acb92acec85c6de714d9e38e7f60f",
    "page_sha256": "3724f2a91636463610f048f287023d8ce0f524525d25e8dc745451c743b250a6",
    "header_sha256": "0988e73d95fcd56c4e4c145c20d7d8b424290be4b0453251908f89595f893009",
    "retrieved_utc": "2026-12-05T04:21:12.762318+00:00"
  },
  {
    "id": "renda2",
    "page_url": "https://renda.konjiki.jp/",
    "header_url": "http://renda.konjiki.jp/data/json/header.json",
    "data_url": "http://renda.konjiki.jp/data/json/data.json",
    "name": "連打難易度表(第二期)",
    "symbol": "≡",
    "rows": 141,
    "sha256": "111663f81efcd5e957d2182ff5581fec07c0f7e8285b3a6ac662caa6514a4942",
    "page_sha256": "c386a75fa2d9708760ad828d7c85821e9cbeea1d54e2b0bec2dd1ca0d4c8403f",
    "header_sha256": "c1d9a5bc41b9204173b8c1ac5e1317194e4bd90a4d465f59a80022960b70e789",
    "retrieved_utc": "2026-12-05T04:21:08.838847+00:00"
  },
  {
    "id": "vertical",
    "page_url": "https://verticalsub.web.fc2.com/table.html",
    "header_url": "https://verticalsub.web.fc2.com/header.json",
    "data_url": "https://script.google.com/macros/s/AKfycbwmeS3DE5GPjw_GcJe51Purh1dAz28OQU_eWULK7UmeR1CI6I0J/exec",
    "name": "縦連打コレクション",
    "symbol": "縦",
    "rows": 547,
    "sha256": "b177414b0c71dd6c9e0300c847cb2b2d8d0ad3d682d9385e9ae1d480e66c8209",
    "page_sha256": "bb7823d11820702dde91c5bbac4067f602cdf44d092ebddbf2501985cb95e2fa",
    "header_sha256": "dc63b47aac4684cc124ad463e2b345f3bf840495b8aa0741870a9350876dcf56",
    "retrieved_utc": "2026-12-05T04:21:12.735390+00:00"
  }
]''')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def run(root):
    destination = root / "sources"
    destination.mkdir(parents=True, exist_ok=True)
    retrieved = []
    for source in SOURCES:
        for suffix, urlfield, hashfield in ((".json", "data_url", "sha256"),
                (".html", "page_url", "page_sha256"),
                (".header.json", "header_url", "header_sha256")):
            path = destination / (source["id"] + suffix)
            cached = path.exists()
            if cached:
                raw = path.read_bytes()
            else:
                request = urllib.request.Request(source[urlfield],
                    headers={"User-Agent": "OpenLR2 pinned public JACK source audit"})
                with urllib.request.urlopen(request, timeout=45) as response:
                    raw = response.read(16_000_001)
                if len(raw) > 16_000_000:
                    raise ValueError("Source size limit")
            if digest(raw) != source[hashfield]:
                raise ValueError("Pinned source hash differs: " + path.name)
            if not cached:
                with path.open("xb") as out:
                    out.write(raw)
            retrieved.append({"file": path.name, "sha256": digest(raw),
                "cached": cached, "checked_utc": datetime.datetime.now(datetime.UTC).isoformat()})
    manifest = destination / "source-manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_bytes()) != SOURCES:
            raise ValueError("Pinned source metadata differs")
    else:
        manifest.write_text(json.dumps(SOURCES, ensure_ascii=False, indent=2) + "\n")
    with (root / "source-retrievals.jsonl").open("a") as out:
        for item in retrieved:
            out.write(json.dumps(item) + "\n")
    print(json.dumps({"sources": len(SOURCES), "artifacts_verified": len(retrieved)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    run(parser.parse_args().root)
