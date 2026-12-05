"""Freeze and collect a small source-stratified JACK regression panel.

All selection, original BMS, source clauses, and per-chart manifests are private.
No scores, model predictions, fitted coefficients, or native chart measurements
are read. Registration is positive context only, never an exhaustive axis label.

    python -B v53/jackcalibration/corpus.py all --private /PRIVATE

The source snapshots in jackcalibration-20261205/sources are checksum pinned.
The plan is frozen before any new original download. Failed or unsupported
originals are recorded without replacements. This script performs zero fits.
"""

import argparse
from collections import Counter, defaultdict
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
V53 = HERE.parent
MD5 = re.compile(r"[0-9a-f]{32}")
SEED = "OpenLR2/JACK/source-panel/20261205/v1/"
BANDS = ("low", "middle", "high")
TABLES = ("insane", "satellite", "stella")
QUALIA = "3544024ea5deff997deb4ce2ce5dbfc2"
SPECIALIST_HASHES = {
    "minijack": "92ccb69376f79442ac987610394d4ee76e7acb92acec85c6de714d9e38e7f60f",
    "vertical": "b177414b0c71dd6c9e0300c847cb2b2d8d0ad3d682d9385e9ae1d480e66c8209",
    "renda2": "111663f81efcd5e957d2182ff5581fec07c0f7e8285b3a6ac662caa6514a4942",
}
OVERJOY_HASH = "47f3c11d0b1dcd99e0282e0759c28142296b3eb93a4cf7a026ea3f09293015a9"
LONG_KINDS = {"counted_four_plus", "long_explicit", "anchor_rehit_explicit"}
SPEC_BANDS = {"vertical": ((0, 4), (4.5, 8), (9, 13)),
              "renda2": ((1, 4), (5, 8), (9, 14)),
              "minijack": ((0, 4), (5, 8), (9, 12))}
NON_SEVEN = re.compile(r"(?i)(?:5|9|14)\s*(?:鍵|keys?)|\b(?:DP|PMS)\b")


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


collector = module("jack_panel_family_helpers", V53 / "notesroles/collect.py")
annotation = module("jack_panel_source_annotations",
                    V53 / "tabletransfer/radarlearn/jackruns/sources/annotations.py")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def packed(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def frozen(path, value):
    raw = value if isinstance(value, bytes) else packed(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != raw:
            raise ValueError("Frozen output differs: " + str(path))
    else:
        with path.open("xb") as out:
            out.write(raw)
    return sha(raw)


def load(path):
    return json.loads(path.read_bytes())


def order(md):
    return sha((SEED + md).encode()), md


def source_band(source, level):
    text = str(level)
    category = None
    if source == "minijack":
        m = re.fullmatch(r"(微縦連|連打複合)(\d+)", text)
        if not m:
            return None, None
        category, text = m.groups()
    try:
        value = float(text)
    except ValueError:
        return None, None
    for band, (lo, hi) in zip(BANDS, SPEC_BANDS[source]):
        if lo <= value <= hi:
            return band, category
    return None, category


def environment(private):
    root = private / "jackcalibration-20261205"
    prior = private / "notesroles-20261205"
    strategy = private / "strategy-20261205"
    cfg = load(V53 / "notesroles/sources.json")
    existing = {r["md5"]: dict(r) for r in load(prior / "manifest.json")["charts"]}
    for row in load(strategy / "cohort.json")["charts"]:
        if row["md5"] not in existing:
            existing[row["md5"]] = {**row, "path": str(strategy / "charts" / (row["md5"] + ".bms")),
                "labels": [], "tables": [{"name": row["table"], "level": str(row["level"]),
                    "band": collector.band(row["table"], row["level"], cfg) if row["table"] in TABLES else "overjoy"}]}
    families = collector.Families()
    old = load(prior / "family-audit.json")
    for members in old["families"].values():
        for md in members:
            families.groups.link(members[0], md)
    for md, reasons in old["uncertain"].items():
        families.uncertain[md].update(reasons)
    for row in existing.values():
        families.add(row, "existing_verified_original")
    records = defaultdict(lambda: {"tables": [], "specialists": [], "expected_sha256": set()})
    sources = []
    for source in [s for s in cfg["sources"] if s["id"] in TABLES] + [{
            "id": "overjoy", "kind": "difficulty", "sha256": OVERJOY_HASH,
            "data_url": "https://rattoto10.github.io/second_table/overjoy_score.json"}]:
        source_id = source["id"]
        src = (strategy / "tables" if source_id == "overjoy" else prior / "sources") / (source_id + ".json")
        raw = src.read_bytes()
        if sha(raw) != source["sha256"]:
            raise ValueError("Difficulty snapshot changed: " + source_id)
        frozen(root / "sources" / (source_id + ".json"), raw)
        sources.append({"id": source_id, "sha256": sha(raw), "data_url": source["data_url"]})
        for row in json.loads(raw):
            md = str(row.get("md5") or "").lower()
            if not MD5.fullmatch(md):
                continue
            families.add(row, source_id)
            r = records[md]
            r.setdefault("title", str(row.get("title") or ""))
            r.setdefault("artist", str(row.get("artist") or ""))
            r["tables"].append({"name": source_id, "level": str(row.get("level", "")),
                "band": collector.band(source_id, row.get("level"), cfg) if source_id in TABLES else "overjoy"})
            digest = str(row.get("sha256") or "").lower()
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                r["expected_sha256"].add(digest)
    source_meta = {s["id"]: s for s in load(root / "sources/source-manifest.json")}
    for source_id, expected in SPECIALIST_HASHES.items():
        raw = (root / "sources" / (source_id + ".json")).read_bytes()
        if sha(raw) != expected:
            raise ValueError("Specialist snapshot changed: " + source_id)
        source = source_meta[source_id]
        sources.append(source)
        for row in json.loads(raw):
            md = str(row.get("md5") or "").lower()
            if not MD5.fullmatch(md):
                continue
            families.add(row, source_id)
            r = records[md]
            r.setdefault("title", str(row.get("title") or ""))
            r.setdefault("artist", str(row.get("artist") or ""))
            digest = str(row.get("sha256") or "").lower()
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                r["expected_sha256"].add(digest)
            band, category = source_band(source_id, row.get("level", ""))
            text = str(row.get("comment") or "")
            evidence = [{"kind": k, "count": n, "phrase": p, "scope": scope, "field": "comment"}
                        for k, n, p, scope in annotation.classify(text)]
            r["specialists"].append({"source_id": source_id, "source_level": str(row.get("level", "")),
                "source_band": band, "category": category,
                "comment": text, "evidence": evidence,
                "description_url": source["page_url"], "data_url": source["data_url"],
                "retrieved_utc": source["retrieved_utc"],
                "explicit_other_key_format": bool(NON_SEVEN.search(str(row.get("title") or "") + " " + text))})
    families.metadata_links()
    for md, r in records.items():
        r.update(md5=md, family=families.groups.root(md), expected_sha256=sorted(r["expected_sha256"]))
    for md, r in existing.items():
        r["pre_panel_family"] = families.groups.root(md)
    return root, existing, records, families, sources


def select(private):
    root, existing, records, families, sources = environment(private)
    used = set()
    selected, cells = [], []
    existing_families = {families.groups.root(md) for md in existing}
    qualia_family = families.groups.root(QUALIA)

    def append(md, slot, reason):
        r = records.get(md, {})
        old = existing.get(md, {})
        family = families.groups.root(md)
        if family in used or family == qualia_family:
            raise ValueError("Family reused or diagnostic Qualia selected")
        used.add(family)
        selected.append({"md5": md, "pre_raw_family": family,
            "title": r.get("title", old.get("title", "")), "artist": r.get("artist", old.get("artist", "")),
            "tables": r.get("tables", old.get("tables", [])), "specialists": r.get("specialists", []),
            "expected_sha256": sorted(set(r.get("expected_sha256", [])) | ({old["sha256"]} if old else set())),
            "selection_slot": slot, "selection_reason": reason,
            "new_original": md not in existing,
            "existing_path": old.get("path"), "comparison_source_context": old.get("labels", []),
            "legacy_family_overlap": old.get("legacy_family_overlap", "unknown"),
            "historical_general_training_overlap": "unknown"})

    # Extreme original controls are fixed first, with no score inspection.
    for level in (2, 5, 8):
        choices = sorted((md for md, r in existing.items() if any(
            t["name"] == "overjoy" and str(t["level"]) == str(level) for t in r.get("tables", []))), key=order)
        choices = [md for md in choices if families.groups.root(md) not in used]
        if choices:
            append(choices[0], ["existing", "overjoy", str(level)], "existing_strategy_original_at_fixed_overjoy_level")
        cells.append({"slot": ["existing", "overjoy", str(level)], "available": len(choices), "selected": int(bool(choices))})
    for ti, table in enumerate(TABLES):
        for bi, band in enumerate(BANDS):
            preferred = "NOTES" if (ti + bi) % 2 == 0 else "DELAY"
            choices = [md for md, r in existing.items() if r.get("labels") and
                not r.get("diagnostic_only", False) and families.groups.root(md) not in used and
                families.groups.root(md) != qualia_family and any(
                    t["name"] == table and t.get("band") == band for t in r.get("tables", []))]
            choices.sort(key=lambda md: (existing[md]["labels"] != [preferred], order(md)))
            if choices:
                append(choices[0], ["existing", table, band],
                       "source_context_alternation_then_seeded_md5; registration_never_JACK_absence")
            cells.append({"slot": ["existing", table, band], "available": len(choices), "selected": int(bool(choices))})

    def available(md):
        family = families.groups.root(md)
        return md not in existing and family not in existing_families and family not in used and family != qualia_family

    for band in BANDS:
        candidates = []
        for md, r in records.items():
            evidence = [s for s in r["specialists"] if s["source_id"] in ("vertical", "renda2") and
                        s["source_band"] == band and not s["explicit_other_key_format"]]
            if not evidence or not available(md):
                continue
            kinds = {e["kind"] for s in evidence for e in s["evidence"]}
            strength = 0 if "counted_four_plus" in kinds else 1 if kinds & LONG_KINDS else 2
            candidates.append((strength, not bool(r["tables"]), order(md), md))
        candidates.sort()
        chosen = []
        for strength, _, _, md in candidates:
            if available(md):
                append(md, ["new", "vertical_or_renda2", band],
                    "explicit_four_plus_count" if strength == 0 else "explicit_long_or_anchor_unsized" if strength == 1 else "specialist_registration_unsized")
                chosen.append(md)
                if len(chosen) == 4:
                    break
        cells.append({"slot": ["new", "vertical_or_renda2", band], "available": len(candidates), "selected": len(chosen)})
    for category in ("微縦連", "連打複合"):
        for band in BANDS:
            choices = sorted((md for md, r in records.items() if available(md) and any(
                s["source_id"] == "minijack" and s["category"] == category and s["source_band"] == band and
                not s["explicit_other_key_format"] for s in r["specialists"])), key=order)
            if choices:
                append(choices[0], ["new", "minijack", category, band], "category_context_only_no_imputed_rehit_length")
            cells.append({"slot": ["new", "minijack", category, band], "available": len(choices), "selected": int(bool(choices))})
    assert len(selected) <= 30 and sum(r["new_original"] for r in selected) <= 18
    plan = {"schema": "openlr2.jackcalibration.source_panel.selection.v1", "seed": SEED,
        "charts": selected, "allocation": cells, "sources": sources,
        "prior_manifest_sha256": sha((private / "notesroles-20261205/manifest.json").read_bytes()),
        "prior_strategy_sha256": sha((private / "strategy-20261205/cohort.json").read_bytes()),
        "collector_sha256": sha(Path(__file__).read_bytes()),
        "selection_inputs": ["public_source_membership", "explicit_source_comment", "source_grade_band", "MD5", "family_metadata"],
        "forbidden_selection_inputs_read": [], "model_fits": 0,
        "semantics": ["Specialist membership is positive presence/context evidence, not absolute severity or whole-song primary-axis truth.",
            "Micro-jack membership does not specify two/three hits or prove absence of four-plus hits.",
            "Source-relative bands do not establish player HARD/recommendation 1-3 coverage.",
            "Other specialist controls are not JACK-negative labels.",
            "No replacements after original download or mechanical measurement.",
            "Current-run new originals do not imply historically unexposed families; old private splits are unavailable."]}
    digest = frozen(root / "selection.json", plan)
    print(json.dumps({"selection_sha256": digest, "planned": len(selected), "new_originals": sum(r["new_original"] for r in selected), "allocation": cells}), flush=True)


def fetch(private):
    root = private / "jackcalibration-20261205"
    plan = load(root / "selection.json")
    viewer = collector.Viewer()
    log = root / "downloads.jsonl"
    previous = {r["md5"]: r for r in (json.loads(line) for line in log.read_text().splitlines())} if log.exists() else {}
    for row in plan["charts"]:
        md = row["md5"]
        if md in previous:
            continue
        path = Path(row["existing_path"]) if not row["new_original"] else root / "charts" / (md + ".bms")
        raw = None
        if path.exists():
            status, raw = "ok", path.read_bytes()
            origin = "verified_existing_original" if not row["new_original"] else "verified_current_cache"
        elif not row["new_original"]:
            status, origin = "missing_existing_original", "existing_manifest"
        else:
            status, raw = viewer.read(md)
            origin = collector.API + md
        if raw is not None:
            if hashlib.md5(raw).hexdigest() != md:
                status, raw = "md5_mismatch", None
            elif row["expected_sha256"] and set(row["expected_sha256"]) != {sha(raw)}:
                status, raw = "table_sha256_mismatch", None
            elif row["new_original"]:
                frozen(path, raw)
        item = {"md5": md, "status": status, "source": origin,
                "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat()}
        if raw is not None:
            item.update(path=str(path), sha256=sha(raw), bytes=len(raw))
        with log.open("a") as out:
            out.write(json.dumps(item, ensure_ascii=False) + "\n")
        print(json.dumps({"status": status, "processed": len(previous) + 1, "planned": len(plan["charts"])}), flush=True)
        previous[md] = item
        if viewer.paused.is_set():
            print("HTTP429: collection paused immediately; remaining plan unchanged", flush=True)
            break


def finalize(private):
    root, existing, records, families, sources = environment(private)
    plan = load(root / "selection.json")
    downloads = {r["md5"]: r for r in (json.loads(line) for line in (root / "downloads.jsonl").read_text().splitlines())}
    paths = {md: Path(row["path"]) for md, row in existing.items()}
    paths.update({md: Path(row["path"]) for md, row in downloads.items() if row["status"] == "ok"})
    families.raw_links(paths)
    existing_roots = {families.groups.root(md) for md in existing}
    used, charts, exclusions = set(), [], []
    for row in plan["charts"]:
        md = row["md5"]
        got = downloads.get(md, {"status": "not_attempted"})
        if got["status"] != "ok":
            exclusions.append({"md5": md, "reason": got["status"], "selection_slot": row["selection_slot"]})
            continue
        raw = paths[md].read_bytes()
        if sha(raw) != got["sha256"] or hashlib.md5(raw).hexdigest() != md:
            raise ValueError("Original changed after download: " + md)
        family = families.groups.root(md)
        metadata = families.raw[md]
        bad = set(metadata["format_flags"]) & {"non_sp_player_header", "player2_channels", "conditional_source"}
        if family in used:
            bad.add("raw_audit_linked_selected_family")
        if bad:
            exclusions.append({"md5": md, "reason": sorted(bad), "selection_slot": row["selection_slot"]})
            continue
        used.add(family)
        seven_channels = bool(re.search(rb"^#\d{3}[15][89]:.*[1-9A-Z]", raw, re.I | re.M))
        uncertain = sorted({reason for member in families.members()[family] for reason in families.uncertain.get(member, ())})
        charts.append({**row, "path": got["path"], "sha256": got["sha256"], "family": family,
            "raw_metadata": metadata, "family_uncertainty": uncertain,
            "family_link_status": "unresolved_links" if uncertain else "no_unresolved_link_found",
            "new_family_relative_to_current_873": row["new_original"] and family not in existing_roots,
            "seven_key_extension_channel_present": seven_channels,
            "keymode_evidence": "explicit_7key_lane_channel" if seven_channels else "source_SP_context_only_missing_extension_lanes",
            "native_format_support": "not_yet_decoded_by_this_collector",
            "model_or_score_selection": False})
    audit = {"families": families.members(), "uncertain": {k: sorted(v) for k, v in families.uncertain.items() if v},
             "links": families.links, "raw_audited_charts": len(paths)}
    family_hash = frozen(root / "family-audit.json", audit)
    manifest = {"schema": "openlr2.jackcalibration.source_panel.v1", "charts": charts, "exclusions": exclusions,
        "selection_sha256": sha((root / "selection.json").read_bytes()), "family_audit_sha256": family_hash,
        "downloads_sha256": sha((root / "downloads.jsonl").read_bytes()), "model_fits": 0,
        "source_semantics": plan["semantics"], "planned": len(plan["charts"]),
        "verified_charts": len(charts), "verified_families": len(used),
        "new_originals": sum(r["new_original"] for r in charts),
        "new_families_relative_to_current_873": sum(r["new_family_relative_to_current_873"] for r in charts),
        "conditional_originals_excluded": True,
        "native_regression_protocol": {"layouts": ["1234567", "7654321", "1357246", "6427531", "1324657", "7564231"],
            "rates": [0.8, 1.0, 1.2], "rates_are_proposed_not_executed": True,
            "devices": ["keyboard", "controller"], "physical_clock": "original timestamps divided by rate; retain simultaneous heads, LN, scratch and TOTAL"}}
    digest = frozen(root / "panel.json", manifest)
    summary = {"schema": "openlr2.jackcalibration.source_panel.aggregate.v1", "panel_sha256": digest,
        "selection_sha256": manifest["selection_sha256"], "collector_sha256": sha(Path(__file__).read_bytes()),
        "source_checksums": {s["id"]: s["sha256"] for s in sources},
        "planned": len(plan["charts"]), "verified_charts": len(charts), "verified_families": len(used),
        "new_originals": manifest["new_originals"], "new_families_relative_to_current_873": manifest["new_families_relative_to_current_873"],
        "unresolved_family_charts": sum(bool(r["family_uncertainty"]) for r in charts),
        "seven_key_extension_present": sum(r["seven_key_extension_channel_present"] for r in charts),
        "selection_reasons": dict(Counter(r["selection_reason"] for r in charts)),
        "verified_allocations": dict(Counter("/".join(r["selection_slot"]) for r in charts)),
        "excluded_reasons": dict(Counter(str(r["reason"]) for r in exclusions)),
        "model_fits": 0, "score_or_model_used_for_selection": False,
        "limitations": plan["semantics"]}
    frozen(root / "collection-summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("select", "fetch", "finalize", "all"))
    parser.add_argument("--private", required=True, type=Path)
    args = parser.parse_args()
    for step in (select, fetch, finalize) if args.command == "all" else (globals()[args.command],):
        step(args.private.resolve())


if __name__ == "__main__":
    main()
