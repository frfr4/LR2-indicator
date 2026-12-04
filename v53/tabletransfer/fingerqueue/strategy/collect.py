"""Collect a small, checksum-pinned physical comparison cohort outside Git.

The selection uses table membership, MD5 order, source support and key counts.
It never reads hand measurements, simulated gauges, ratings or player records.
"""
import argparse
from bisect import bisect_right
from collections import Counter
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.request

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
sys.path.insert(0, str(HERE.parents[1]))
from collect_charts import API, Viewer
from plans import load_chart

SOURCE_RECORD = HERE.parents[1] / "results/sources.json"
SLOTS = (("insane", (1, 3, 5, 8, 12, 16, 20, 24, 25)),
         ("overjoy", (2, 5, 8)))
FIXED = (
    dict(md5="7dadc443b149a5f33d8e595dd94b66ec", title="PAPARAZZI",
         sha256="8da551e6576d68aa7e6117838f058e1d439cbafa28ba52784504c6b95add9067",
         ranges={"A": [10, 14], "B": [32, 36]}),
    dict(md5="e5b14c4dcd1df58a047ba33caa88663a", title="conflict [INFELNO]",
         sha256="035ab85a5db6adf4c94305c182c400b4ff389325f0683586ae6230285e0175f6",
         ranges={"A": [30, 34], "B": [16, 20]}),
)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def now():
    return datetime.datetime.now(datetime.UTC).isoformat()


def write_once(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("refusing to replace different source bytes: " + path.name)
    else:
        with path.open("xb") as out:
            out.write(raw)


def save(root, data):
    target = root / "cohort.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)


def tables(root, allow_download):
    provenance = json.loads(SOURCE_RECORD.read_text(encoding="utf-8"))
    rows, checks = {}, {}
    for name, _ in SLOTS:
        record = provenance["files"][name + ".json"]
        path = root / "tables" / (name + ".json")
        if not path.exists():
            if not allow_download:
                raise FileNotFoundError(path)
            req = urllib.request.Request(record["source"], headers={"User-Agent": "OpenLR2 physical strategy verification"})
            with urllib.request.urlopen(req, timeout=25) as response:
                raw = response.read(16_000_001)
            if len(raw) > 16_000_000 or digest(raw) != record["sha256"]:
                raise ValueError("downloaded table differs from pinned snapshot: " + name)
            write_once(path, raw)
        raw = path.read_bytes()
        if digest(raw) != record["sha256"]:
            raise ValueError("table checksum mismatch: " + name)
        entries = json.loads(raw.decode("utf-8-sig"))
        ids = [str(row.get("md5", "")).lower() for row in entries]
        if len(set(ids)) != len(ids) or not all(re.fullmatch("[0-9a-f]{32}", md) for md in ids):
            raise ValueError("invalid or duplicated table MD5: " + name)
        rows[name] = {md: row for md, row in zip(ids, entries)}
        checks[name] = dict(source=record["source"], sha256=digest(raw), bytes=len(raw), rows=len(entries))
    return rows, checks


def range_counts(chart, ranges):
    result = {}
    for label, (lo, hi) in ranges.items():
        if not (0 <= lo < hi <= chart["bars"] and hi - lo == 4):
            raise ValueError("invalid four-bar window")
        begin, end = chart["bar_beats"][lo], chart["bar_beats"][hi]
        notes = [n for n in chart["targets"] if begin <= n.beat < end]
        keys = sum(n.lane < 8 for n in notes)
        if not keys:
            raise ValueError("empty keyboard window")
        result[label] = dict(keys=keys, scratches=sum(n.lane == 8 for n in notes))
    intervals = sorted(ranges.values())
    if any(a[1] > b[0] for a, b in zip(intervals, intervals[1:])):
        raise ValueError("overlapping comparison windows")
    return result


def choose_ranges(chart):
    """First half and second half, fixed four-bar windows, then earliest tie."""
    middle = chart["bars"] // 2
    by_bar = Counter(bisect_right(chart["bar_beats"], n.beat) - 1
                     for n in chart["targets"] if n.lane < 8)
    ranges = {}
    for label, lo, hi in (("A", 0, middle), ("B", middle, chart["bars"])):
        candidates = [(sum(by_bar[b] for b in range(start, start + 4)), start)
                      for start in range(lo, hi - 3)]
        if not candidates:
            raise ValueError("half-chart shorter than four bars")
        heads, start = min(candidates, key=lambda pair: (-pair[0], pair[1]))
        if not heads:
            raise ValueError("half-chart has no nonempty four-bar keyboard window")
        ranges[label] = [start, start + 4]
    range_counts(chart, ranges)
    return ranges


def describe(chart, title, role, table, level, ranges):
    return {**{k: chart[k] for k in ("md5", "sha256", "rank", "total", "heads", "bpm", "bars", "clock_error_s")},
            "title": title, "role": role, "table": table, "level": level,
            "ranges": ranges, "range_counts": range_counts(chart, ranges),
            "source": API + chart["md5"]}


class RateLimited(Exception):
    pass


def fetch_chart(root, md, viewer):
    path = root / "charts" / (md + ".bms")
    if path.exists():
        if hashlib.md5(path.read_bytes()).hexdigest() != md:
            raise ValueError("cached source MD5 mismatch: " + md)
        return "cached", path
    status, raw = viewer.read(md)
    if status != "ok":
        return status, None
    write_once(path, raw)
    return "downloaded", path


def verify(root, source):
    data = json.loads((root / "cohort.json").read_text(encoding="utf-8"))
    _, checks = tables(root, False)
    if checks != data["table_checksums"]:
        raise ValueError("manifest table checksums differ")
    if data["source_decoder_sha256"] != digest(source.read_bytes()):
        raise ValueError("source decoder differs from selection")
    if data["selection_code_sha256"] != digest(Path(__file__).read_bytes()) or data["plans_code_sha256"] != digest((HERE / "plans.py").read_bytes()):
        raise ValueError("selection/support code differs from frozen manifest")
    used = set()
    for row in data["charts"]:
        if row["md5"] in used:
            raise ValueError("cohort contains duplicate MD5")
        used.add(row["md5"])
        chart = load_chart(root / "charts" / (row["md5"] + ".bms"), source, row["sha256"])
        ranges = row["ranges"] if row["role"] == "fixed" else choose_ranges(chart)
        current = describe(chart, row["title"], row["role"], row["table"], row["level"], ranges)
        if current != row:
            raise ValueError("selected source/window metadata differs: " + row["md5"])
    print("verified", len(used), "charts; status", data["status"], flush=True)
    return data


def collect(root, source):
    path = root / "cohort.json"
    previous = None
    if path.exists():
        previous = path.read_bytes()
        if json.loads(previous)["status"] == "complete":
            return verify(root, source)
        write_once(root / "cohort-history" / (digest(previous) + ".json"), previous)
    table, checks = tables(root, True)
    data = dict(schema="openlr2-physical-strategy-cohort-1", status="collecting", created_utc=now(),
                table_checksums=checks, source_provenance="v53/tabletransfer/results/sources.json",
                source_provenance_sha256=digest(SOURCE_RECORD.read_bytes()),
                source_decoder_sha256=digest(source.read_bytes()),
                selection_code_sha256=digest(Path(__file__).read_bytes()),
                plans_code_sha256=digest((HERE / "plans.py").read_bytes()),
                selection_rule=dict(levels={name: list(levels) for name, levels in SLOTS},
                                    order="ascending lowercase MD5, excluding already selected MD5",
                                    maximum_attempts_per_slot=4,
                                    acceptance="plans.load_chart support and two nonempty four-bar windows",
                                    windows="maximum keyboard heads within each bar-count half; earliest starting bar breaks ties",
                                    first_half_end="floor(chart.bars / 2)",
                                    reads_predictions_or_player_records=False),
                limitations=["A small physical comparison cohort, not new player ground truth.",
                             "Prior family/train/holdout assignments are unavailable; no independence claim.",
                             "Table levels are sampling strata, not calibrated EASY/HARD or radar labels.",
                             "Raw BMS files remain outside the Git repository."],
                charts=[], slots=[], attempts=[], skips=[])
    if previous is not None:
        data["previous_incomplete_manifest_sha256"] = digest(previous)
    save(root, data)
    viewer, used = Viewer(), set()

    def candidate(md, role, name, level, expected_sha=None, fixed_ranges=None, fallback_title=None):
        event = dict(md5=md, role=role, table=name, level=level, source=API + md, checked_utc=now())
        status, file = fetch_chart(root, md, viewer)
        event["fetch"] = status
        if file is None:
            event["status"] = status
            data["attempts"].append(event)
            data["skips"].append(event.copy())
            save(root, data)
            if status in ("http_429", "paused"):
                raise RateLimited("HTTP 429: stopped immediately")
            print(name, level, md, status, flush=True)
            return None
        event["sha256"] = digest(file.read_bytes())
        try:
            chart = load_chart(file, source, expected_sha)
            ranges = fixed_ranges if fixed_ranges is not None else choose_ranges(chart)
            title = table.get(name, {}).get(md, {}).get("title", fallback_title or md)
            row = describe(chart, title, role, name, level, ranges)
        except (ValueError, subprocess.CalledProcessError) as exc:
            event.update(status="unsupported", reason=str(exc))
            data["attempts"].append(event)
            data["skips"].append(event.copy())
            save(root, data)
            print(name, level, md, "unsupported:", str(exc), flush=True)
            return None
        event["status"] = "selected"
        data["attempts"].append(event)
        data["charts"].append(row)
        used.add(md)
        save(root, data)
        print(name, level, md, "selected", row["ranges"], flush=True)
        return row

    try:
        for fixed in FIXED:
            memberships = [(name, int(rows[fixed["md5"]]["level"])) for name, rows in table.items()
                           if fixed["md5"] in rows and str(rows[fixed["md5"]]["level"]).isdigit()]
            name, level = memberships[0] if memberships else ("fixed", None)
            if candidate(fixed["md5"], "fixed", name, level, fixed["sha256"], fixed["ranges"], fixed["title"]) is None:
                raise ValueError("fixed source unavailable or unsupported: " + fixed["md5"])
        for name, levels in SLOTS:
            for level in levels:
                all_ids = sorted(md for md, row in table[name].items() if str(row["level"]) == str(level))
                ids = [md for md in all_ids if md not in used]
                slot = dict(table=name, level=level, listed=len(all_ids), excluded_selected=sorted(set(all_ids) & used),
                            attempted=[], selected=None)
                data["slots"].append(slot)
                for md in ids[:4]:
                    slot["attempted"].append(md)
                    row = candidate(md, "comparison", name, level)
                    if row is not None:
                        slot["selected"] = md
                        break
                if slot["selected"] is None:
                    data["skips"].append(dict(table=name, level=level, status="slot_unfilled", attempts=len(slot["attempted"])))
                save(root, data)
        data["status"] = "complete"
        data["completed_utc"] = now()
    except RateLimited as exc:
        data.update(status="paused_http_429", stopped_utc=now(), stop_reason=str(exc))
        save(root, data)
        raise
    except Exception as exc:
        data.update(status="failed", stopped_utc=now(), stop_reason=str(exc))
        save(root, data)
        raise
    save(root, data)
    return verify(root, source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path, help="private output directory outside the Git repository")
    parser.add_argument("--source", type=Path, help="compiled source decoder; default PRIVATE/tools/source")
    parser.add_argument("--verify", action="store_true", help="verify the frozen cohort offline without collecting")
    args = parser.parse_args()
    root = args.private.resolve()
    if root.is_relative_to(REPO):
        parser.error("raw chart destination must be outside the repository")
    os.umask(0o077)
    root.mkdir(parents=True, exist_ok=True)
    source = (args.source or root / "tools/source").resolve()
    if args.verify:
        verify(root, source)
    else:
        collect(root, source)


if __name__ == "__main__":
    main()
