"""Confirm candidate family links using checksum-verified original metadata.

Historical families are only merged, never split. A common title alone or a
shared WAV list alone is insufficient. Original bytes and chart crosswalks stay
in the supplied private directory.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import combinations
import hashlib
import json
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "v53/tabletransfer"))
from families import Groups, GENERIC, titles
from family_sources import words, artist_key, wave_signature, related, ARTIST_LINE, TITLE_LINE


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("--public", type=Path)
    args = p.parse_args()
    root = args.private.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("Original data and per-chart crosswalk must stay private")
    before = json.loads((root / "family-crosswalk.json").read_bytes())
    old = {r["md5"]: r for r in before["crosswalk"]}
    groups = Groups()
    for k, r in old.items():
        groups.link(k, r["family"])
    meta, missing = {}, []
    wanted = {k for c in before["changed_components"] for k in c["members"]}
    for k in sorted(wanted):
        path = root / "charts" / (k + ".bms")
        if not path.exists():
            missing.append(k)
            continue
        raw = path.read_bytes()
        if hashlib.md5(raw).hexdigest() != k:
            raise ValueError("Original MD5 differs: " + k)
        ts = words(raw, TITLE_LINE)
        ar = {artist_key(v) for v in words(raw, ARTIST_LINE)} - {""}
        ns = {s for t in ts for s in titles(t)} - GENERIC
        wav, n = wave_signature(raw)
        meta[k] = {"sha256": sha(raw), "titles": ts, "artists": sorted(ar),
                   "names": sorted(ns), "wav_sha256": wav.hex() if wav else None,
                   "wave_count": n}
    confirmed, refused = [], []
    for component in before["changed_components"]:
        members = [k for k in component["members"] if k in meta]
        for a, b in combinations(members, 2):
            if old[a]["family"] == old[b]["family"]:
                continue
            x, y = meta[a], meta[b]
            same_artist = bool(set(x["artists"]) & set(y["artists"]))
            compatible_title = related(x["names"], y["names"])
            exact_title = any(len(t) >= 3 for t in set(x["names"]) & set(y["names"]))
            same_wav = x["wav_sha256"] is not None and x["wav_sha256"] == y["wav_sha256"]
            reason = "raw_wav_artist_title" if same_artist and compatible_title and same_wav else (
                "raw_title_artist" if same_artist and exact_title else None)
            row = {"left": a, "right": b, "common_artist": same_artist,
                   "compatible_title": compatible_title, "same_wav": same_wav}
            if reason:
                groups.link(a, b)
                confirmed.append({**row, "evidence": reason})
            else:
                refused.append(row)
    by_family = defaultdict(list)
    for k in old:
        by_family[groups.root(k)].append(k)
    # Existing protected families keep all newly related charts outside fitting.
    protected = {groups.root(k) for k, r in old.items() if not r["dev"]}
    crosswalk = [{"md5": k, "old_family": old[k]["family"], "family": groups.root(k),
                  "old_development": old[k]["dev"],
                  "development": old[k]["dev"] and groups.root(k) not in protected}
                 for k in sorted(old)]
    result = {"schema": "v54-gauge-confirmed-families-1", "crosswalk": crosswalk,
              "source_sha256": {k: r["sha256"] for k, r in meta.items()},
              "raw_metadata": meta, "confirmed_links": confirmed, "refused_pairs": refused,
              "missing": missing, "metadata_crosswalk_sha256": sha((root / "family-crosswalk.json").read_bytes())}
    raw = (json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False)+"\n").encode()
    (root / "confirmed-families.json").write_bytes(raw)
    changed_components = [members for members in by_family.values()
                          if len({old[k]["family"] for k in members}) > 1]
    clocks = root.parent / "prepared/clocks"
    with clocks.open() as fp:
        timed = {line.split(None, 1)[0] for line in fp}
    rows = [r for r in crosswalk if r["md5"] in timed]
    dev = [r for r in rows if r["development"]]
    removed = [r for r in rows if r["old_development"] and not r["development"]]
    report = {"schema": "v54-gauge-original-family-confirmation-1",
              "candidate_originals": len(wanted), "originals_verified": len(meta), "missing_originals": len(missing),
              "confirmed_cross_family_pairs": len(confirmed), "rejected_cross_family_pairs": len(refused),
              "confirmed_evidence": dict(Counter(r["evidence"] for r in confirmed)),
              "confirmed_merge_components": len(changed_components),
              "merged_catalog_charts": sum(map(len, changed_components)),
              "historical_timed_development_charts": sum(r["old_development"] for r in rows),
              "corrected_timed_development_charts": len(dev),
              "corrected_timed_development_families": len({r["family"] for r in dev}),
              "timed_development_charts_removed_for_protected_family": len(removed),
              "development_outside_family_overlap_after_correction": len(
                  {r["family"] for r in dev} & {r["family"] for r in rows if not r["development"]}),
              "confirmed_crosswalk_sha256": sha(raw),
              "original_manifest_sha256": sha((root / "raw-source-manifest.json").read_bytes()),
              "code_sha256": sha(Path(__file__).read_bytes()),
              "new_fits": 0, "outside_targets_opened": False,
              "limitations": ["This is a scoped audit of metadata-detected candidates, not a fresh all-original family audit.",
                              "Existing historical over-grouping remains conservative; unrelated charts are not split after seeing outcomes.",
                              "The historical outside cohort has been repeatedly examined before; correcting family overlap does not make it a new untouched test."]}
    if args.public:
        args.public.parent.mkdir(parents=True, exist_ok=True)
        args.public.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
