"""Collect a source-only NOTES/DELAY contrast; all per-chart data stay private.

Example (normal Python, which supplies the existing collector's NumPy import)::

    python -B v53/notesroles/collect.py all --root /PRIVATE/notesroles-20261205 \
        --reuse /PRIVATE/strategy-20261205/charts \
        --legacy-manifest /PRIVATE/strategy-20261205/cohort.json

Commands sources/select/fetch/finalize can also be run separately. Source hashes
and selection are immutable. A changed upstream snapshot requires a reviewed new
configuration and output directory. No score executable, model, or chart feature
is read. Failed downloads are recorded without outcome-dependent replacement.
"""

import argparse
from collections import Counter, defaultdict
import concurrent.futures
import csv
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE.parent / "tabletransfer"))
from collect_charts import API, Viewer
from families import GENERIC, Groups, hashes, near_candidates, source_url, titles
from family_sources import ARTIST_LINE, TITLE_LINE, artist_key, related, wave_signature, words

MD5 = re.compile(r"[0-9a-f]{32}")
SHA256 = re.compile(r"[0-9a-f]{64}")
TABLES = ("insane", "satellite", "stella")
BANDS = ("low", "middle", "high")
ROLES = ("NOTES", "DELAY")
ROW = re.compile(rb"^#\d{3}([0-9A-Z]{2}):([^\r\n]+)", re.I | re.M)
PUBLIC_LEGACY = (
    "v53/review/round1.tsv", "v53/independent/examples.tsv",
    "v53/notesseparation/results/real-charts.tsv",
    "v53/returns/results/review.tsv", "v53/cadence/results/review.tsv",
    "v53/balance/results/reviews.json",
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def new(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Frozen output differs; use a new directory: " + str(path))
        return
    with path.open("xb") as out:
        out.write(raw)


def config():
    return json.loads((HERE / "sources.json").read_bytes())


def download(url):
    with urllib.request.urlopen(urllib.request.Request(
            url, headers={"User-Agent": "OpenLR2 source-only pattern-role collection"}),
            timeout=45) as response:
        raw = response.read(16_000_001)
    if len(raw) > 16_000_000:
        raise ValueError("Source size limit: " + url)
    return raw


def snapshots(root, cfg):
    records = []
    for source in cfg["sources"]:
        artifacts = [(".json", "data_url", "sha256")]
        if source["kind"] == "specialist":
            artifacts += [(".html", "page_url", "page_sha256"),
                          (".header.json", "header_url", "header_sha256")]
        files = []
        for suffix, urlkey, hashkey in artifacts:
            path = root / "sources" / (source["id"] + suffix)
            cached = path.exists()
            raw = path.read_bytes() if cached else download(source[urlkey])
            if sha(raw) != source[hashkey]:
                raise ValueError("Upstream/cache snapshot changed: " + source["id"] + suffix)
            new(path, raw)
            files.append({"path": str(path.relative_to(root)), "url": source[urlkey],
                          "sha256": sha(raw), "bytes": len(raw)})
        rows = json.loads((root / "sources" / (source["id"] + ".json")).read_bytes())
        if not isinstance(rows, list) or len(rows) != source["rows"]:
            raise ValueError("Source row count changed: " + source["id"])
        records.append({**source, "artifacts": files})
    new(root / "source-manifest.json", packed({"sources": records,
        "configuration_sha256": sha((HERE / "sources.json").read_bytes()),
        "snapshot_date_kst": cfg["snapshot_date_kst"]}))
    return records


def band(table, level, cfg):
    try:
        n = int(level)
    except (ValueError, TypeError):
        return "ungraded"
    for name, (lo, hi) in cfg["selection"]["bands"][table].items():
        if lo <= n <= hi:
            return name
    return "ungraded"


def legacy(extra):
    paths = {REPO / name for name in PUBLIC_LEGACY}
    paths.update((REPO / "v53").glob("**/examples.tsv"))
    paths.update((REPO / "v53").glob("**/examples.json"))
    for section in ("review1", "review2"):
        base = REPO / "v53/tabletransfer/fingerqueue" / section
        paths.update(p for p in base.rglob("*") if p.suffix in (".py", ".json", ".tsv", ".md"))
    paths.update(extra)
    known = defaultdict(set)
    metadata = []
    sources = []
    exact = re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])")
    for path in sorted(paths):
        if not path.exists():
            continue
        raw = path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        label = str(path.relative_to(REPO)) if path.is_relative_to(REPO) else path.name
        ids = {m.lower() for m in exact.findall(text)}
        for md in ids:
            known[md].add(label)
        # Titles are allowed solely for family linkage; no judgment/score column is used.
        if path.suffix == ".tsv":
            for row in csv.DictReader(io.StringIO(text), delimiter="\t"):
                md = (row.get("md5") or "").lower()
                if MD5.fullmatch(md):
                    metadata.append({"md5": md, "title": row.get("title", ""),
                                     "artist": row.get("artist", "")})
        elif path.suffix == ".json":
            try:
                obj = json.loads(raw)
                rows = obj.get("charts", []) if isinstance(obj, dict) else obj
                for row in rows if isinstance(rows, list) else []:
                    if isinstance(row, dict) and MD5.fullmatch(str(row.get("md5", ""))):
                        metadata.append({k: row.get(k, "") for k in ("md5", "title", "artist")})
            except (ValueError, TypeError):
                pass
        sources.append({"source": label, "sha256": sha(raw), "chart_ids": len(ids)})
    return dict(known), metadata, sources


class Families:
    def __init__(self):
        self.groups = Groups()
        self.names = defaultdict(set)
        self.artists = defaultdict(set)
        self.records = defaultdict(list)
        self.links = []
        self.uncertain = defaultdict(set)
        self.raw = {}

    def link(self, a, b, reason):
        if a != b and self.groups.root(a) != self.groups.root(b):
            self.links.append({"md5": a, "other": b, "evidence": reason})
            self.groups.link(a, b)

    def add(self, row, origin):
        md = str(row.get("md5", "")).strip().lower()
        if not MD5.fullmatch(md):
            return
        self.groups.root(md)
        self.records[md].append((row, origin))
        self.names[md].update(t for t in titles(str(row.get("title") or "")) if t not in GENERIC)
        artist = artist_key(str(row.get("artist") or ""))
        if len(artist) >= 2:
            self.artists[md].add(artist)

    def metadata_links(self):
        bytitle, byurl, bysha, byartist = {}, {}, {}, {}
        for md in sorted(self.records):
            for row, _ in self.records[md]:
                digest = str(row.get("sha256") or "").lower()
                if SHA256.fullmatch(digest):
                    self.link(md, bysha.setdefault(digest, md), "identical_table_sha256")
                for field in ("org_md5", "org_md5s", "old_md5", "new_md5", "previous_md5"):
                    for other in hashes(row.get(field)):
                        self.link(md, other, field)
                url = str(row.get("url") or "")
                token = source_url(url)
                parsed = urlsplit(url)
                if parsed.hostname == "venue.bmssearch.net" and re.fullmatch(r"/[^/]+/\d+/?", parsed.path):
                    token = "venue.bmssearch.net" + parsed.path.rstrip("/")
                if token:
                    other = byurl.setdefault(token, md)
                    if other != md:
                        # A pack archive can contain several songs; title compatibility is required.
                        if related(self.names[md], self.names[other]):
                            self.link(md, other, "specific_original_url_and_title")
                        else:
                            self.uncertain[md].add("shared_distribution_url_different_title")
                            self.uncertain[other].add("shared_distribution_url_different_title")
            for name in sorted(self.names[md]):
                if len(name) >= 3:
                    other = bytitle.setdefault(name, md)
                    if other != md:
                        if self.artists[md] and self.artists[other] and not self.artists[md] & self.artists[other]:
                            self.uncertain[md].add("canonical_title_composer_disagreement")
                            self.uncertain[other].add("canonical_title_composer_disagreement")
                        self.link(md, other, "canonical_normalized_title")
                if len(name) >= 2:
                    for composer in self.artists[md]:
                        self.link(md, byartist.setdefault((name, composer), md), "title_and_artist")
        compact = defaultdict(set)
        for md, names in self.names.items():
            token = min(names, key=lambda t: (len(t), t), default="")
            if len(token) >= 5:
                compact[token].add(md)
        for a, b in near_candidates(compact):
            left, right = compact[a], compact[b]
            if {self.groups.root(k) for k in left} != {self.groups.root(k) for k in right}:
                for md in left | right:
                    self.uncertain[md].add("near_title_unresolved")

    def raw_links(self, paths):
        titleartist, sounds = {}, defaultdict(list)
        for md, path in sorted(paths.items()):
            raw = path.read_bytes()
            if hashlib.md5(raw).hexdigest() != md:
                raise ValueError("Raw family-audit MD5 mismatch: " + md)
            ts, ar = words(raw, TITLE_LINE), words(raw, ARTIST_LINE)
            for title in ts:
                self.names[md].update(titles(title) - GENERIC)
            self.artists[md].update(a for s in ar if len(a := artist_key(s)) >= 2)
            sound, count = wave_signature(raw)
            if sound:
                sounds[sound].append(md)
            flags = set()
            player = re.search(rb"^#PLAYER\s+(\d+)", raw, re.M | re.I)
            if player and player[1] not in (b"1", b"3"):
                flags.add("non_sp_player_header")
            for channel, payload in ROW.findall(raw):
                channel = channel.upper()
                if not payload.strip(b"0 \t"):
                    continue
                if channel[:1] in (b"2", b"6", b"E"):
                    flags.add("player2_channels")
                if channel[:1] in (b"5", b"6"):
                    flags.add("long_note_channels")
                if channel[:1] in (b"D", b"E"):
                    flags.add("mine_channels")
                if channel in (b"03", b"08", b"09"):
                    flags.add("bpm_or_stop_channels")
            if re.search(rb"^#(?:RANDOM|IF|SWITCH)\b", raw, re.M | re.I):
                flags.add("conditional_source")
            self.raw[md] = {"titles": ts, "artists": ar,
                            "wave_name_signature_sha256": sound.hex() if sound else None,
                            "distinctive_wave_names": count, "format_flags": sorted(flags)}
            for title in self.names[md]:
                if len(title) >= 2:
                    for composer in self.artists[md]:
                        self.link(md, titleartist.setdefault((title, composer), md), "raw_title_and_artist")
        # Raw aliases may connect an unfetched legacy example through its public title.
        self.metadata_links()
        for bucket in sounds.values():
            for i, a in enumerate(bucket):
                for b in bucket[i + 1:]:
                    if self.groups.root(a) == self.groups.root(b):
                        continue
                    if self.artists[a] & self.artists[b] and related(self.names[a], self.names[b]):
                        self.link(a, b, "raw_distinctive_wav_artist_title")
                    else:
                        self.uncertain[a].add("shared_wav_without_title_artist_confirmation")
                        self.uncertain[b].add("shared_wav_without_title_artist_confirmation")

    def members(self):
        out = defaultdict(list)
        for md in sorted(self.groups.parent):
            out[self.groups.root(md)].append(md)
        return out


def catalog(root, cfg, legacy_paths):
    family = Families()
    records = defaultdict(lambda: {"tables": [], "evidence": [], "expected_sha256": set()})
    source_stats = {}
    for source in cfg["sources"]:
        rows = json.loads((root / "sources" / (source["id"] + ".json")).read_bytes())
        valid = []
        for row in rows:
            md = str(row.get("md5") or "").strip().lower()
            if not MD5.fullmatch(md):
                continue
            valid.append(md)
            family.add(row, source["id"])
            r = records[md]
            r.setdefault("title", str(row.get("title") or ""))
            r.setdefault("artist", str(row.get("artist") or ""))
            digest = str(row.get("sha256") or "").lower()
            if SHA256.fullmatch(digest):
                r["expected_sha256"].add(digest)
            level = str(row.get("level", ""))
            if source["kind"] == "difficulty":
                item = {"name": source["id"], "level": level, "band": band(source["id"], level, cfg)}
                if item not in r["tables"]:
                    r["tables"].append(item)
            else:
                pending = bool(re.search("保留|査定中", level))
                r["evidence"].append({"source_id": source["id"], "label": source["label"],
                    "source_level": level, "status": "pending" if pending else "registered",
                    "subsection": level.lower().startswith("sub"),
                    "description_url": source["page_url"], "data_url": source["data_url"],
                    "observed_utc": source.get("observed_utc"),
                    "public_comment": str(row.get("comment") or "")})
        source_stats[source["id"]] = {"rows": len(rows), "valid_md5_rows": len(valid),
            "unique_md5": len(set(valid)), "invalid_md5_rows": len(rows) - len(valid)}
    known, oldmeta, oldsources = legacy(legacy_paths)
    for row in oldmeta:
        family.add(row, "legacy_example")
    for md in known:
        family.groups.root(md)
    family.metadata_links()
    result = {}
    for md, r in records.items():
        # The requested Qualia diagnostic is currently outside the three main
        # difficulty tables. Keep it solely as an explicit diagnostic anchor.
        if not r["tables"] and md != cfg["selection"]["qualia_md5"]:
            continue
        labels = sorted({e["label"] for e in r["evidence"]})
        active = sorted({e["label"] for e in r["evidence"] if e["status"] == "registered"})
        kind = "mixed" if len(labels) == 2 else labels[0].lower() + "_only" if labels else "unobserved"
        result[md] = {**r, "md5": md, "labels": labels, "active_labels": active,
                      "role_kind": kind, "family": family.groups.root(md),
                      "expected_sha256": sorted(r["expected_sha256"])}
    return result, family, known, {"sources": source_stats, "legacy_sources": oldsources}


def choose(root, cfg, records, families, audits):
    rule = cfg["selection"]
    seed = rule["seed"]
    order = lambda md: (sha((seed + md).encode()), md)
    selected, allocations = {}, []
    family_count = Counter()
    qualia = rule["qualia_md5"]
    qualia_family = families.groups.root(qualia)
    cells = {}
    for role in ROLES:
        for table in TABLES:
            for region in BANDS:
                key = (role, table, region)
                cells[key] = {md: t["level"] for md, r in records.items()
                    if r["labels"] == [role] and r["active_labels"] == [role]
                    and r["family"] != qualia_family for t in r["tables"]
                    if t["name"] == table and t["band"] == region}

    def count(key):
        return sum(md in selected for md in cells[key])

    def take(key):
        pool = cells[key]
        available = [md for md in pool if md not in selected]
        if not available:
            return False
        levels = Counter(pool[md] for md in pool if md in selected)
        md = min(available, key=lambda k: (levels[pool[k]] > 0,
            family_count[records[k]["family"]], levels[pool[k]], order(k)))
        selected[md] = {"panel": "principal", "allocation": list(key), "pre_raw_family": records[md]["family"]}
        family_count[records[md]["family"]] += 1
        return True

    target = rule["principal_per_role"]
    for role in ROLES:
        keys = [k for k in cells if k[0] == role]
        while True:
            changed = False
            for key in keys:
                if count(key) < rule["initial_per_band"][key[2]]:
                    changed |= take(key)
            if not changed:
                break
        # If source coverage is scarce in one table, preserve role balance and log it.
        while sum(records[md]["labels"] == [role] for md in selected) < target:
            possible = [k for k in keys if any(md not in selected for md in cells[k])]
            if not possible:
                break
            key = min(possible, key=lambda k: (count(k) / rule["initial_per_band"][k[2]], k))
            take(key)
        for key in keys:
            allocations.append({"role": key[0], "table": key[1], "band": key[2],
                "initial_quota": rule["initial_per_band"][key[2]], "pool": len(cells[key]),
                "selected_memberships": count(key),
                "levels_available": sorted(set(cells[key].values()), key=int),
                "levels_selected": sorted({lv for md, lv in cells[key].items() if md in selected}, key=int)})

    def panel(name, candidates, limit):
        # Spread diagnostic rows over table/level and family without looking at notes.
        coverage = Counter()
        for _ in range(limit):
            available = [md for md in candidates if md not in selected]
            if not available:
                return
            def rank(md):
                tablelevels = [(t["name"], t["level"]) for t in records[md]["tables"]]
                return (min((coverage[t] for t in tablelevels), default=0),
                        family_count[records[md]["family"]], order(md))
            md = min(available, key=rank)
            selected[md] = {"panel": name, "allocation": [], "pre_raw_family": records[md]["family"]}
            family_count[records[md]["family"]] += 1
            coverage.update((t["name"], t["level"]) for t in records[md]["tables"])

    diagnostic = rule["diagnostics"]
    panel("mixed", [md for md, r in records.items() if r["role_kind"] == "mixed"], diagnostic["mixed_max"])
    panel("multi_table", [md for md, r in records.items() if len(r["tables"]) > 1 and r["labels"]], diagnostic["multi_table_max"])
    panel("pending", [md for md, r in records.items() if r["labels"] and r["labels"] != r["active_labels"]], diagnostic["pending_max"])
    if qualia in records:
        selected[qualia] = {"panel": "qualia", "allocation": [], "pre_raw_family": qualia_family}
    result = {"schema": "openlr2.notesroles.selection.v1", "configuration_sha256": sha((HERE / "sources.json").read_bytes()),
        "source_manifest_sha256": sha((root / "source-manifest.json").read_bytes()),
        "selection_reads_model_or_note_features": False, "rules": rule,
        "selected": [{"md5": md, **row} for md, row in sorted(selected.items())],
        "allocations": allocations, "source_counts": audits["sources"],
        "legacy_sources": audits["legacy_sources"],
        "pool_counts": dict(Counter(r["role_kind"] for r in records.values()))}
    new(root / "selection.json", packed(result))
    new(root / "metadata-families.json", packed({"families": families.members(), "links": families.links}))
    print(json.dumps({"stage": "selection", "selected": len(selected),
        "panels": dict(Counter(x["panel"] for x in selected.values())),
        "role_sets": dict(Counter("+".join(records[k]["labels"]) for k in selected)),
        "metadata_families": len({records[k]["family"] for k in selected})}), flush=True)
    return result


def cache_paths(roots, wanted):
    out = {}
    for folder in roots:
        for path in sorted(folder.rglob("*.bms")):
            if path.stem in wanted:
                out.setdefault(path.stem, path)
    return out


def fetch(root, records, selection, reuse, retry, workers):
    wanted = {row["md5"] for row in selection["selected"]}
    log = root / "retrieval.jsonl"
    history = {}
    if log.exists():
        for line in log.read_text().splitlines():
            r = json.loads(line)
            history[r["md5"]] = r
    caches = cache_paths([root / "charts", *reuse], wanted)
    valid = set()
    root.joinpath("charts").mkdir(exist_ok=True)
    with log.open("a") as out:
        def save(md, status, raw, source):
            item = {"md5": md, "status": status, "source": source,
                    "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat()}
            if raw is not None:
                digest = sha(raw)
                if hashlib.md5(raw).hexdigest() != md:
                    raise ValueError("Cache/download MD5 mismatch: " + md)
                expected = records[md]["expected_sha256"]
                if expected and expected != [digest]:
                    item["status"] = "table_sha_mismatch"
                else:
                    path = root / "charts" / (md + ".bms")
                    new(path, raw)
                    item.update(status="ok", sha256=digest, bytes=len(raw), path=str(path))
                    valid.add(md)
            history[md] = item
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
            out.flush()

        for md, path in sorted(caches.items()):
            raw = path.read_bytes()
            previous = history.get(md)
            if previous and previous["status"] == "ok" and path.parent == root / "charts":
                if hashlib.md5(raw).hexdigest() != md or sha(raw) != previous["sha256"]:
                    raise ValueError("Previously verified cache changed: " + md)
                valid.add(md)
            else:
                save(md, "ok", raw, "verified_cache:" + str(path))
        pending = sorted(wanted - valid, key=lambda md: sha(("fetch/" + md).encode()))
        if not retry:
            pending = [md for md in pending if md not in history or history[md]["status"] == "paused"]
        print(json.dumps({"stage": "fetch", "verified_cache": len(valid), "pending": len(pending)}), flush=True)
        viewer = Viewer()
        todo = iter(pending)
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            active = {}
            def fill():
                while len(active) < workers and not viewer.paused.is_set():
                    md = next(todo, None)
                    if md is None:
                        break
                    active[pool.submit(viewer.read, md)] = md
            fill()
            while active:
                ready, _ = concurrent.futures.wait(active, return_when=concurrent.futures.FIRST_COMPLETED)
                for future in ready:
                    md = active.pop(future)
                    status, raw = future.result()
                    save(md, status, raw, API + md)
                    done += 1
                    if done % 40 == 0:
                        print(json.dumps({"stage": "fetch", "done": done, "pending_at_start": len(pending),
                            "verified": len(valid), "statuses": dict(Counter(v["status"] for v in history.values()))}), flush=True)
                fill()
        if viewer.paused.is_set():
            raise SystemExit("HTTP 429: collection stopped immediately; selection is preserved.")
    print(json.dumps({"stage": "fetch_complete", "verified": len(valid), "selected": len(wanted),
                      "statuses": dict(Counter(v["status"] for v in history.values()))}), flush=True)


def finalize(root, cfg, records, family, known, audits, selection, reuse):
    selected = {row["md5"]: row for row in selection["selected"]}
    history = {}
    for line in (root / "retrieval.jsonl").read_text().splitlines():
        r = json.loads(line)
        history[r["md5"]] = r
    rawpaths = cache_paths([root / "charts", *reuse], set(selected) | set(known))
    family.raw_links(rawpaths)
    members = family.members()
    legacy_by_family = defaultdict(set)
    uncertain_by_family = defaultdict(set)
    for md, reasons in known.items():
        legacy_by_family[family.groups.root(md)].update(reasons)
    for md, reasons in family.uncertain.items():
        uncertain_by_family[family.groups.root(md)].update(reasons)
    qualia_family = family.groups.root(cfg["selection"]["qualia_md5"])
    rows = []
    attempts = []
    for md, choice in sorted(selected.items()):
        r = records[md]
        status = history.get(md, {"status": "not_attempted"})
        attempts.append({"md5": md, "panel": choice["panel"], **status})
        if status["status"] != "ok":
            continue
        path = root / "charts" / (md + ".bms")
        raw = path.read_bytes()
        if hashlib.md5(raw).hexdigest() != md or sha(raw) != status["sha256"]:
            raise ValueError("Final source checksum mismatch: " + md)
        fam = family.groups.root(md)
        reasons = []
        if choice["panel"] != "principal":
            reasons.append("selected_" + choice["panel"] + "_diagnostic")
        if fam == qualia_family:
            reasons.append("qualia_family")
        legacy_evidence = sorted(legacy_by_family[fam])
        if legacy_evidence:
            reasons.append("previously_individually_reviewed_family")
        if len(r["labels"]) != 1 or r["labels"] != r["active_labels"]:
            reasons.append("mixed_or_pending_source_evidence")
        uncertainty = sorted(uncertain_by_family[fam])
        rows.append({"md5": md, "sha256": status["sha256"], "path": str(path),
            "title": r["title"], "artist": r["artist"], "family": fam,
            "pre_raw_family": choice["pre_raw_family"], "family_members_in_metadata": len(members[fam]),
            "family_link_status": "unresolved_links" if uncertainty else "no_unresolved_link_found",
            "family_uncertainty": uncertainty, "tables": r["tables"], "labels": r["labels"],
            "role_kind": r["role_kind"], "role_evidence": r["evidence"],
            "panel": choice["panel"], "selection_slots": choice["allocation"],
            "diagnostic_only": bool(reasons), "diagnostic_reason": reasons,
            "legacy_family_overlap": "known_reviewed_family" if legacy_evidence else "no_known_reviewed_family",
            "legacy_flags": ["individually_reviewed_family"] if legacy_evidence else [],
            "legacy_evidence": legacy_evidence, "historical_general_training_overlap": "unknown",
            "current_training_holdout": "not_assigned_by_collector",
            "source": status["source"], "retrieved_utc": status["retrieved_utc"],
            "raw_metadata": family.raw.get(md, {})})
    bytable = {}
    for table in TABLES:
        bytable[table] = {}
        levels = sorted({t["level"] for r in records.values() for t in r["tables"] if t["name"] == table},
                        key=lambda n: (not n.isdigit(), int(n) if n.isdigit() else n))
        for level in levels:
            chosen = [r for r in rows if any(t["name"] == table and t["level"] == level for t in r["tables"])]
            bytable[table][level] = {"charts": len(chosen), "role_sets": dict(Counter("+".join(r["labels"]) for r in chosen)),
                "principal_eligible": sum(not r["diagnostic_only"] for r in chosen)}
    summary = {"selected": len(selected), "verified": len(rows), "unique_md5": len({r["md5"] for r in rows}),
        "families": len({r["family"] for r in rows}), "labels": dict(Counter("+".join(r["labels"]) for r in rows)),
        "panels": dict(Counter(r["panel"] for r in rows)),
        "principal_eligible": dict(Counter("+".join(r["labels"]) for r in rows if not r["diagnostic_only"])),
        "legacy_reviewed_charts": sum(bool(r["legacy_flags"]) for r in rows),
        "unresolved_family_charts": sum(bool(r["family_uncertainty"]) for r in rows),
        "qualia_charts": sum("qualia_family" in r["diagnostic_reason"] for r in rows),
        "retrieval_status": dict(Counter(a["status"] for a in attempts)), "by_table_level": bytable,
        "family_links": dict(Counter(r["evidence"] for r in family.links))}
    new(root / "family-audit.json", packed({"families": members, "links": family.links,
        "raw_audited_charts": len(rawpaths), "uncertain": {k: sorted(v) for k, v in sorted(family.uncertain.items())}}))
    result = {"schema": "openlr2.notesroles.corpus.v1", "charts": rows, "attempts": attempts,
        "summary": summary, "sources": json.loads((root / "source-manifest.json").read_bytes()),
        "selection_sha256": sha((root / "selection.json").read_bytes()),
        "family_audit_sha256": sha((root / "family-audit.json").read_bytes()),
        "collector_sha256": sha(Path(__file__).read_bytes()), "legacy_source_audit": audits["legacy_sources"],
        "label_semantics": cfg["label_semantics"], "limitations": cfg["limitations"],
        "training_runs_performed": 0, "selection_uses_s_or_candidate_features": False,
        "private_original_historical_splits_available": False,
        "partition_assignment": "deferred_until_final_family_manifest_is_frozen"}
    new(root / "manifest.json", packed(result))
    new(root / "summary.json", packed(summary))
    new(root / "chart-SHA256SUMS", "".join(r["sha256"] + "  charts/" + r["md5"] + ".bms\n" for r in rows).encode())
    print(json.dumps({"stage": "finalized", "manifest_sha256": sha((root / "manifest.json").read_bytes()),
        **{k: v for k, v in summary.items() if k != "by_table_level"}}, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("sources", "select", "fetch", "finalize", "all"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--reuse", type=Path, action="append", default=[])
    parser.add_argument("--legacy-manifest", type=Path, action="append", default=[])
    parser.add_argument("--retry-failures", action="store_true")
    parser.add_argument("--workers", type=int, default=6, choices=range(1, 7))
    args = parser.parse_args()
    os.umask(0o077)
    root = args.root.resolve()
    if root.is_relative_to(REPO):
        raise SystemExit("Raw charts and auxiliary labels must stay outside Git.")
    root.mkdir(parents=True, exist_ok=True)
    cfg = config()
    snapshots(root, cfg)
    if args.command == "sources":
        return
    records, family, known, audits = catalog(root, cfg, args.legacy_manifest)
    selection = choose(root, cfg, records, family, audits)
    if args.command in ("fetch", "all"):
        fetch(root, records, selection, args.reuse, args.retry_failures, args.workers)
    if args.command in ("finalize", "all"):
        finalize(root, cfg, records, family, known, audits, selection, args.reuse)


if __name__ == "__main__":
    main()
