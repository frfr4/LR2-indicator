"""Recover only the exact old public 97-primary and 47-JACK panel originals.

No score is read for selection. Original bytes and all chart-level routing stay
outside Git. Failed, conditional, or unsupported originals are recorded and
never replaced by another chart. This is a reused regression panel, not new
human evidence, training, or an external accuracy holdout.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BLOCKED = {"conditional_source", "non_sp_player_header", "player2_channels"}


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    obj = importlib.util.module_from_spec(spec)
    sys.modules[name] = obj
    spec.loader.exec_module(obj)
    return obj


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_once(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Frozen regression source output differs: " + path.name)
    else:
        with path.open("xb") as out:
            out.write(data)


def run(private):
    private = private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Originals must stay outside the repository")
    root = private / "jackcalibration-20261205"
    work = root / "regression-originals"
    rawdir = work / "charts"
    rawdir.mkdir(parents=True, exist_ok=True)
    inventory = module("jack_regression_inventory", HERE / "audit_corpus.py")
    source = module("jack_regression_viewer", HERE.parent / "tabletransfer/collect_charts.py")
    family_helper = module("jack_regression_raw_support", HERE.parent / "notesroles/collect.py")

    ballot_file = HERE.parent / "review/round1.tsv"
    specialist_file = HERE.parent / "returns/results/specialists.tsv"
    with ballot_file.open(encoding="utf-8-sig", newline="") as f:
        primary = {r["md5"] for r in csv.DictReader(f, delimiter="\t") if r["primary"]}
    with specialist_file.open(encoding="utf-8-sig", newline="") as f:
        specialists = {r["md5"] for r in csv.DictReader(f, delimiter="\t")}
    assert len(primary) == 97 and len(specialists) == 47
    targets = sorted(primary | specialists)
    assert len(targets) == 144 and all(re.fullmatch("[a-f0-9]{32}", md) for md in targets)
    previous, provenance = inventory.inputs(private)
    existing = {r["md5"]: r for r in previous}
    panel_path = root / "panel.json"
    for row in load(panel_path)["charts"]:
        existing.setdefault(row["md5"], row)
    provenance["jack_source_panel_sha256"] = digest(panel_path)
    source_files = {"prior_public_primary": {"file": "v53/review/round1.tsv", "sha256": digest(ballot_file)},
                    "prior_jack_specialists": {"file": "v53/returns/results/specialists.tsv", "sha256": digest(specialist_file)}}
    expected = {md: set() for md in targets}
    table_hashes = {}
    for name in ("insane", "satellite", "stella", "overjoy", "minijack", "vertical", "renda2"):
        path = root / "sources" / (name + ".json")
        if not path.exists():
            continue
        table_hashes[name] = digest(path)
        for row in load(path):
            md, sha = str(row.get("md5") or "").lower(), str(row.get("sha256") or "").lower()
            if md in expected and re.fullmatch("[a-f0-9]{64}", sha):
                expected[md].add(sha)
    selection = {"schema": "openlr2.jackcalibration.old_regression.selection.v1",
        "charts": [{"md5": md, "prior_public_primary": md in primary,
                    "prior_jack_specialist": md in specialists, "existing_original": md in existing,
                    "expected_public_sha256": sorted(expected[md])} for md in targets],
        "source_evidence": source_files, "existing_inputs": provenance,
        "public_table_sha256": table_hashes, "existing_total_originals": len(existing),
        "existing_primary_overlap": len(primary & set(existing)),
        "existing_specialist_overlap": len(specialists & set(existing)),
        "new_requested_originals": sum(md not in existing for md in targets),
        "selection_used_scores": False, "substitution_allowed": False,
        "historical_known_panel": True, "actual_fits": 0}
    write_once(work / "selection.json", selection)
    print(json.dumps({k: selection[k] for k in ("existing_total_originals", "existing_primary_overlap",
        "existing_specialist_overlap", "new_requested_originals")}), flush=True)

    paths, records, problems = {}, {}, []
    ledger = work / "downloads.jsonl"
    if ledger.exists():
        for line in ledger.read_text().splitlines():
            row = json.loads(line)
            records[row["md5"]] = row

    def verified(md, path, expected_manifest=None):
        raw = path.read_bytes()
        if hashlib.md5(raw).hexdigest() != md:
            raise ValueError("Existing original MD5 mismatch: " + md)
        sha = hashlib.sha256(raw).hexdigest()
        if expected_manifest and sha != expected_manifest:
            raise ValueError("Existing manifest SHA mismatch: " + md)
        if expected[md] and expected[md] != {sha}:
            return sha, "public_sha_mismatch"
        paths[md] = path
        return sha, "ok"

    for md in targets:
        if md in existing:
            row = existing[md]
            path = Path(row["path"])
            sha, status = verified(md, path, row["sha256"])
            records[md] = {"md5": md, "sha256": sha, "status": status, "path": str(path),
                           "acquisition": "reuse_verified_current_original"}
        elif (rawdir / (md + ".bms")).exists():
            path = rawdir / (md + ".bms")
            sha, status = verified(md, path)
            if md not in records:
                records[md] = {"md5": md, "sha256": sha, "status": status, "path": str(path),
                               "acquisition": "reuse_exact_prior_attempt"}

    pending = [md for md in targets if md not in records]
    viewer = source.Viewer()
    with ledger.open("a", encoding="utf-8") as log, ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(viewer.read, md): md for md in pending}
        for count, future in enumerate(as_completed(futures), 1):
            md = futures[future]
            status, raw = future.result()
            row = {"md5": md, "status": status, "source_url": source.API + md,
                   "retrieved_utc": datetime.datetime.now(datetime.UTC).isoformat(),
                   "acquisition": "public_exact_md5_viewer"}
            if raw is not None:
                assert hashlib.md5(raw).hexdigest() == md
                sha = hashlib.sha256(raw).hexdigest()
                row["sha256"] = sha
                row["bytes"] = len(raw)
                path = rawdir / (md + ".bms")
                if expected[md] and expected[md] != {sha}:
                    row["status"] = "public_sha_mismatch"
                else:
                    with path.open("xb") as out:
                        out.write(raw)
                    row["path"] = str(path)
                    paths[md] = path
            records[md] = row
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
            log.flush()
            if count % 20 == 0 or count == len(pending):
                print(json.dumps({"downloads_completed": count, "downloads_requested": len(pending),
                                  "exact_originals_available": len(paths), "rate_limit_paused": viewer.paused.is_set()}), flush=True)

    families = family_helper.Families()
    families.raw_links(paths)
    decoder = private / "strategy-20261205/tools/source"
    decoder_sha = digest(decoder)
    supported = []
    for md in targets:
        if md not in paths:
            problems.append({**records[md], "included": False})
            continue
        path = paths[md]
        flags = families.raw[md]["format_flags"]
        blocked = sorted(BLOCKED.intersection(flags))
        if blocked:
            problems.append({**records[md], "included": False, "excluded_format_flags": blocked})
            continue
        proc = subprocess.run([str(decoder), str(path)], capture_output=True, timeout=30)
        if proc.returncode or not proc.stdout.startswith(b"M "):
            problems.append({**records[md], "included": False, "decoder_returncode": proc.returncode,
                             "decoder_stderr": proc.stderr.decode("utf-8", errors="replace")[-2000:]})
            continue
        fields = proc.stdout.splitlines()[0].split()
        count = int(fields[3])
        if count <= 0:
            problems.append({**records[md], "included": False, "reason": "no_judged_heads"})
            continue
        supported.append({"md5": md, "sha256": digest(path), "path": str(path),
            "prior_public_primary": md in primary, "prior_jack_specialist": md in specialists,
            "acquisition": records[md]["acquisition"], "native_format_support": "decoded_SP7",
            "format_flags": flags, "decoder_judged_heads": count,
            "decoder_output_sha256": hashlib.sha256(proc.stdout).hexdigest(),
            "source_family_from_current_manifest": existing[md].get("family") if md in existing else None})
    output = {"schema": "openlr2.jackcalibration.old_regression.originals.v1", "charts": supported,
        "requested_unique_charts": len(targets), "originals_acquired": len(paths),
        "native_supported_charts": len(supported), "primary_requested": 97, "jack_specialist_requested": 47,
        "primary_supported": sum(c["prior_public_primary"] for c in supported),
        "jack_specialist_supported": sum(c["prior_jack_specialist"] for c in supported),
        "excluded_or_missing": problems, "source_evidence": source_files,
        "selection_sha256": digest(work / "selection.json"), "downloads_sha256": digest(ledger),
        "decoder_binary_sha256": decoder_sha, "source_sha256": digest(Path(__file__)),
        "original_format_helper_sha256": digest(HERE.parent / "notesroles/collect.py"),
        "historical_known_panel": True, "latest_private_label_revisions_available": False,
        "human_jack_absolute_score_truth_available": False, "selection_used_scores": False,
        "substitution_performed": False, "actual_fits": 0,
        "next_step": "Recompute adopted S and frozen candidate on each supported original; preserve and report baseline/catalog mismatches."}
    write_once(root / "regression-panel.json", output)
    print(json.dumps({k: output[k] for k in ("requested_unique_charts", "originals_acquired", "native_supported_charts",
        "primary_supported", "jack_specialist_supported", "actual_fits")}), flush=True)
    print(json.dumps({"regression_panel_sha256": digest(root / "regression-panel.json")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_root", type=Path)
    run(parser.parse_args().private_root)
