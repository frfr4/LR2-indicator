"""Install v57 JACK/CHORD/TECH source into an exact isolated v54 tree.

This stages every changed file before writing, preserves non-7-key caches and
S gauge/statistics, and creates a source-derived radar cache identity. It never
builds Windows, dispatches Actions, or renames an old catalog as a new result.
The separately recomputed charts-v57.tsv must accompany any future package.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PARENT_CACHE = "radar_v54_da2f46ca2ac806fe_chart"
CATALOG_FILE = "charts-v57.tsv"
MANIFEST = "LR2/chart_radar/v57-install.json"
BASELINE = {
    "LR2/chart_radar/tempo_q.hpp": "17989f730536b5476a91737be698e953579435a966668b93a837df26f440ceaf",
    "LR2/chart_radar/catalog.hpp": "05d994c6636ab261f62858396de0930cc8116c9e5e1617272b93fe868c24fc18",
    "LR2/chart_radar/sections.hpp": "5a14cab8cc0a1bab5e742c182cd91a9178fe7558cab71d1410f5f888ed028bcf",
    "LR2/chart_radar/model44.hpp": "c9c7e2398d0776c44c5734f3b1ae3cdb3bf40f1092aa5835c04c252c6fe84196",
    "LR2/chart_radar/tests/v47_runtime_check.cpp": "52fe5a51847601ecb19692218b484f69c93ce1f67ac6a27a4c0897f59a5a2afd",
}
SOURCE_HEADERS = {
    "v57_display_source.hpp": "v57/motion/display_source.hpp",
    "v57_return_support.hpp": "v57/motion/return_support.hpp",
}


def normalized(path: Path) -> bytes:
    return path.read_bytes().replace(b"\r\n", b"\n")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def headers() -> dict[str, str]:
    declared = json.loads((HERE / "runtime/headers.json").read_text())
    declared = declared.get("headers", declared)
    if not isinstance(declared, dict):
        raise ValueError("Expected installed-header to repository-source mapping")
    result = dict(SOURCE_HEADERS)
    for name, relative in declared.items():
        if not isinstance(relative, str) or Path(name).name != name or not name.endswith((".hpp", ".inl")):
            raise ValueError("Invalid runtime header mapping")
        source = (REPO / relative).resolve()
        if not source.is_relative_to(HERE) or not source.is_file():
            raise ValueError("Runtime source must be an existing v57 file")
        if name in result:
            raise ValueError("Duplicate source helper in runtime mapping")
        result[name] = source.relative_to(REPO).as_posix()
    return result


def fingerprint() -> str:
    sources = {"v57/install.py", "v57/runtime/native.patch", "v57/runtime/headers.json",
               *headers().values()}
    h = hashlib.sha256(PARENT_CACHE.encode())
    for relative in sorted(sources):
        h.update(relative.encode() + b"\0")
        h.update(normalized(REPO / relative))
    return h.hexdigest()[:16]


def cache_table() -> str:
    return "radar_v57_" + fingerprint() + "_chart"


def replace_once(source: str, old: str, new: str) -> str:
    if source.count(old) != 1:
        raise ValueError("Pinned source replacement is ambiguous: " + old[:100])
    return source.replace(old, new, 1)


def timing_source(source: str) -> str:
    source = replace_once(source, "namespace chart_radar::v53::returns_o {",
                          '#include "v57_display_source.hpp"\nnamespace chart_radar::v53::returns_o {')
    return replace_once(source,
                        "const auto cost=tempo_q::measure(tempo_q::source(keys),total);",
                        "const auto cost=::chart_radar::v57::source::measure(keys,total);")


def catalog_source(source: str) -> str:
    if source.count(PARENT_CACHE) != 3:
        raise ValueError("Unexpected v54 create/read/write cache routes")
    source = source.replace(PARENT_CACHE, cache_table())
    source = replace_once(source, '"charts-v54.tsv"', '"' + CATALOG_FILE + '"')
    anchor = "        auto v53sjModes=query(ptr,\"SELECT 1 FROM sqlite_master WHERE type='table' AND name='radar_v53sj_7cf790500fb6610e_chart'\");"
    preserved = (
        "        auto v54Modes=query(ptr,\"SELECT 1 FROM sqlite_master WHERE type='table' AND name='"
        + PARENT_CACHE + "'\");\n"
        "        if(sqlite3_step(v54Modes.get())==SQLITE_ROW)readCache(ptr,\"SELECT * FROM "
        + PARENT_CACHE + " WHERE mode<>7\",entries);\n"
    )
    source = replace_once(source, anchor, preserved + anchor)
    if 'readTable(path.parent_path()/"' + CATALOG_FILE + '",entries,&poor,false,true);' not in source:
        raise ValueError("Recomputed timed-only catalog contract changed")
    return source


def describe() -> dict:
    return {"version": "v57", "cache_table": cache_table(), "catalog_file": CATALOG_FILE,
            "parent_cache": PARENT_CACHE, "gauge_model": "unchanged v54/S",
            "changed_axes": ["JACK", "CHORD", "TECH"],
            "old_7key_radar_cache_reused": False, "non7_cache_preserved": True,
            "catalog_policy": "separately recomputed timed rows only",
            "windows_build_started": False}


def install(root: Path) -> bool:
    root = root.resolve()
    manifest = root / MANIFEST
    if manifest.exists():
        previous = json.loads(manifest.read_text())
        if previous["cache_table"] != cache_table():
            raise ValueError("Another v57 source is installed; use a fresh isolated v54 copy")
        for relative, expected in previous["installed_sha256"].items():
            if sha(normalized(root / relative)) != expected:
                raise ValueError("Preserve modified installed file: " + relative)
        return False
    for relative, expected in BASELINE.items():
        if sha(normalized(root / relative)) != expected:
            raise ValueError("Expected exact v54 baseline: " + relative)
    source_headers = headers()
    with tempfile.TemporaryDirectory(prefix="v57-stage-", dir=root.parent) as temporary:
        stage = Path(temporary)
        for relative in BASELINE:
            output = stage / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(normalized(root / relative))
        radar = stage / "LR2/chart_radar"
        tempo = radar / "tempo_q.hpp"
        tempo.write_text(timing_source(tempo.read_text()), encoding="utf-8")
        for name, source in source_headers.items():
            (radar / name).write_bytes(normalized(REPO / source))
        patch = normalized(HERE / "runtime/native.patch")
        if patch.strip():
            subprocess.run(["git", "apply", "--check", "--ignore-space-change", "-"],
                           cwd=stage, input=patch, check=True)
            subprocess.run(["git", "apply", "--ignore-space-change", "-"],
                           cwd=stage, input=patch, check=True)
        catalog = radar / "catalog.hpp"
        catalog.write_text(catalog_source(catalog.read_text()), encoding="utf-8")
        check = radar / "tests/v47_runtime_check.cpp"
        check.write_text(replace_once(check.read_text(), '"charts-v54.tsv"',
                                      '"' + CATALOG_FILE + '"'), encoding="utf-8")
        files = {p.relative_to(stage).as_posix(): p.read_bytes()
                 for p in stage.rglob("*") if p.is_file()}
        allowed = {*BASELINE, *("LR2/chart_radar/" + name for name in source_headers)}
        if set(files) != allowed:
            raise ValueError("Unexpected native patch output")
        for relative in files:
            target = root / relative
            if relative not in BASELINE and target.exists():
                raise FileExistsError("Preserve existing runtime helper: " + relative)
            if target.with_name(target.name + ".v57-installing").exists():
                raise FileExistsError("Preserve interrupted installation: " + relative)
        record = {**describe(), "baseline_sha256": BASELINE,
                  "installed_sha256": {name: sha(raw) for name, raw in sorted(files.items())},
                  "catalog_copied_or_promoted_by_installer": False}
        # All source validation has completed before any target is changed.
        for relative, raw in files.items():
            target = root / relative
            pending = target.with_name(target.name + ".v57-installing")
            pending.write_bytes(raw)
            pending.replace(target)
        manifest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exact_v54_copy", type=Path, nargs="?")
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    if args.describe:
        print(json.dumps(describe(), indent=2))
    elif args.exact_v54_copy is None:
        parser.error("Provide an isolated exact v54 source tree")
    else:
        changed = install(args.exact_v54_copy)
        print(json.dumps({**describe(), "installed_now": changed}, indent=2))
