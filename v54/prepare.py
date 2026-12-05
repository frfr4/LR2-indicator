"""Restore S, install v54, and optionally prepare verified Windows inputs.

This prepares source and assets only. It never invokes CMake, a compiler, GitHub
Actions, a game, or a package publisher. Existing destinations are preserved.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
UPSTREAM = "09b666a9595d81a1f13126bcf1c1850afa83381b"
PAYLOAD = "ffbb09c0773a6a8c4cd2bdf2dc37091a458d31a2"
OLD_ZIP = REPO / "v53/builds/OpenLR2_v53S_Windows_x64.zip"
OLD_ZIP_SHA256 = "53df873f920b12c5a52a37f9a7619338042cab77f01e912932af46905ec2de9f"
RADAR = PurePosixPath("LR2files/Theme/KCOOL_WMIX_FHD/WMIX/select/radar")
OLD_EXCLUDED = {"OpenLR2_indicator Patched.exe", "OpenLR2HandRisk.exe", "인수인계.TXT",
                (RADAR / "charts-v53s.tsv").as_posix()}

CMAKE = """

# Verified v54 build preparation. No retired S catalog gate is used here.
add_library(OpenLR2Tech STATIC LR2/chart_radar/tech_mina.cpp dep/Etterna/MinaCalc/MinaCalc.cpp)
target_compile_features(OpenLR2Tech PRIVATE cxx_std_23)
target_compile_definitions(OpenLR2Tech PRIVATE STANDALONE_CALC NOMINMAX WIN32_LEAN_AND_MEAN)
target_link_libraries(OpenLR2Lib PRIVATE OpenLR2Tech)
add_executable(OpenLR2HandRisk EXCLUDE_FROM_ALL hand_replay.cpp)
add_executable(OpenLR2V54Catalog EXCLUDE_FROM_ALL v54_catalog_check.cpp)
add_executable(OpenLR2V54CacheCheck EXCLUDE_FROM_ALL v54_cache_probe.cpp)
foreach(t OpenLR2HandRisk OpenLR2V54Catalog OpenLR2V54CacheCheck)
  target_compile_features(${t} PRIVATE cxx_std_17)
  target_compile_definitions(${t} PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
  target_include_directories(${t} PRIVATE LR2/chart_radar)
  target_link_libraries(${t} PRIVATE SQLite OpenLR2Tech)
endforeach()
"""


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(ok, why: str) -> None:
    if not ok:
        raise ValueError(why)


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def verify_catalog(path: Path, manifest_path: Path, description: dict) -> tuple[bytes, dict]:
    require(path.is_file() and manifest_path.is_file(),
            "The recalculated v54 catalog and its manifest must exist; old S tables cannot be renamed")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    require(manifest.get("schema") == "v54-timed-catalog-1" and manifest.get("version") == "v54",
            "Unknown v54 catalog manifest schema")
    require(manifest["cache_table"] == description["cache_table"] and
            manifest["catalog_file"] == description["catalog_file"],
            "Catalog was calculated for a different runtime fingerprint")
    packed = path.read_bytes()
    require(digest(packed) == manifest["gzip_sha256"], "Catalog gzip SHA-256 mismatch")
    table = gzip.decompress(packed)
    require(digest(table) == manifest["tsv_sha256"], "Catalog TSV SHA-256 mismatch")
    rows = [line.split("\t") for line in table.decode("utf-8").splitlines()]
    require(bool(rows) and len(rows) == manifest["rows"] and
            manifest["source_counts"] == {"timed": len(rows)}, "Invalid timed row count")
    require(len({row[0] for row in rows}) == len(rows), "Duplicate catalog chart")
    for row in rows:
        require(len(row) == 15 and re.fullmatch("[0-9a-f]{32}", row[0]) and row[-1] == "timed",
                "Only valid recalculated timed rows may enter the v54 package")
        values = [float(value) for value in row[1:14]]
        require(all(math.isfinite(value) for value in values) and all(value >= 0 for value in values[:8]),
                "Invalid catalog numeric value")
        require(row[9] in ("0", "1") and 0 <= int(row[10]) <= 100 and 0 <= int(row[11]) <= 9000,
                "Invalid catalog traits or POOR cost")
    return table, manifest


def original_assets() -> dict[str, bytes]:
    require(OLD_ZIP.is_file() and digest(OLD_ZIP.read_bytes()) == OLD_ZIP_SHA256,
            "Pinned S play package is missing or changed")
    with zipfile.ZipFile(OLD_ZIP) as archive:
        require(archive.testzip() is None, "Pinned S package CRC failed")
        names = archive.namelist()
        require(len(names) == len({name.casefold() for name in names}) and OLD_EXCLUDED <= set(names),
                "Unexpected S package paths")
        keep = set(names) - OLD_EXCLUDED
        require(len(keep) == 150, "Expected 150 unchanged S game assets")
        result = {}
        for name in sorted(keep):
            path = PurePosixPath(name)
            info = archive.getinfo(name)
            require(not path.is_absolute() and ".." not in path.parts and "\\" not in name and
                    not info.is_dir() and not stat.S_ISLNK(info.external_attr >> 16),
                    "Unsafe package member")
            result[name] = archive.read(name)
    return result


def new_destination(path: Path) -> Path:
    path = path.absolute()
    require(not path.exists() and not path.is_symlink(), "Preserve existing destination: " + str(path))
    require(path.parent.is_dir(), "Create the destination parent first: " + str(path.parent))
    return path.parent.resolve() / path.name


def prepare(args) -> dict:
    installer = load_module("v54_prepare_installer", HERE / "install.py")
    description = installer.describe()
    source_commit = git(REPO, "rev-parse", "HEAD")
    source_dirty = bool(git(REPO, "status", "--porcelain"))
    if args.source_commit:
        require(re.fullmatch("[0-9a-fA-F]{40}", args.source_commit) and
                args.source_commit.lower() == source_commit, "Source commit does not match the checked-out revision")
        require(not source_dirty, "Exact source-commit preparation requires a clean worktree")
    base = args.upstream.resolve()
    git(base, "cat-file", "-e", UPSTREAM + "^{commit}")
    git(REPO, "cat-file", "-e", PAYLOAD + "^{commit}")
    destination = new_destination(args.destination)
    stage_destination = new_destination(args.stage) if args.stage else None
    if stage_destination:
        require(destination != stage_destination and not destination.is_relative_to(stage_destination) and
                not stage_destination.is_relative_to(destination), "Source and stage destinations overlap")
    require(not destination.is_relative_to(base) and not destination.is_relative_to(REPO),
            "Use a separate output directory outside both source repositories")
    table, manifest = verify_catalog(args.catalog, args.manifest, description)
    assets = original_assets() if stage_destination else {}
    notes = args.handoff.read_text(encoding="utf-8-sig") if stage_destination else ""
    fixture = (HERE / "builds/cache_fixture.bms").read_bytes()
    fixture_md5 = hashlib.md5(fixture).hexdigest()
    record = {"schema": "v54-build-preparation-1", **description,
              "source_commit": source_commit, "source_worktree_dirty": source_dirty,
              "upstream_commit": UPSTREAM, "payload_commit": PAYLOAD,
              "catalog_manifest_sha256": digest(args.manifest.read_bytes()),
              "catalog_gzip_sha256": manifest["gzip_sha256"], "catalog_tsv_sha256": manifest["tsv_sha256"],
              "catalog_rows": manifest["rows"],
              "catalog_relative_path": (RADAR / description["catalog_file"]).as_posix(),
              "source_package_sha256": OLD_ZIP_SHA256 if stage_destination else None,
              "reused_files_sha256": {name: digest(raw) for name, raw in assets.items()},
              "cache_fixture_md5": fixture_md5, "cache_fixture_sha256": digest(fixture),
              "prepare_script_sha256": digest(Path(__file__).read_bytes()),
              "windows_game_build_or_package_started": False}
    # All input, path, fingerprint, archive and catalog checks finish before a
    # caller-visible destination is created. Installation uses a private copy.
    with ExitStack() as stack:
        temporary = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="v54-prepare-", dir=destination.parent)))
        game = temporary / "game"
        subprocess.run([sys.executable, "-BS", str(REPO / "v53/workspace/restore_s.py"), str(base), str(game)], check=True)
        require(installer.install(game), "Expected a fresh S-to-v54 installation")
        require(not installer.install(game), "v54 source installation is not idempotent")
        require(installer.describe() == description, "v54 source fingerprint changed during preparation")
        installed = json.loads((game / installer.MANIFEST).read_text(encoding="utf-8"))
        record["installed_runtime_sha256"] = installed["installed_sha256"]
        generated = (
            "#pragma once\n#include <cstddef>\nnamespace v54_build {\n"
            + "inline constexpr char cache_table[] = " + json.dumps(description["cache_table"]) + ";\n"
            + "inline constexpr char catalog_file[] = " + json.dumps(description["catalog_file"]) + ";\n"
            + "inline constexpr std::size_t catalog_rows = " + str(manifest["rows"]) + ";\n"
            + "inline constexpr char catalog_sha256[] = " + json.dumps(manifest["tsv_sha256"]) + ";\n}\n")
        (game / "v54_build.hpp").write_text(generated, encoding="utf-8")
        for source, target in ((REPO / "v53/risk/hand_replay.cpp", "hand_replay.cpp"),
                               (HERE / "builds/catalog_check.cpp", "v54_catalog_check.cpp"),
                               (HERE / "integration/cache_probe.cpp", "v54_cache_probe.cpp"),
                               (HERE / "builds/verify_stage.py", "v54_verify_stage.py"),
                               (HERE / "builds/package.py", "v54_package.py"),
                               (HERE / "builds/package-handoff.txt", "v54_package_handoff.txt")):
            require(not (game / target).exists(), "Unexpected existing build helper: " + target)
            shutil.copyfile(source, game / target)
        with (game / "CMakeLists.txt").open("a", encoding="utf-8") as file:
            file.write(CMAKE)
        fixtures = game / "v54-build-fixtures"
        fixtures.mkdir()
        (fixtures / (fixture_md5 + ".bms")).write_bytes(fixture)
        staged = None
        if stage_destination:
            stage_tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="v54-assets-", dir=stage_destination.parent)))
            staged = stage_tmp / "stage"
            staged.mkdir()
            for name, raw in assets.items():
                target = staged / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
            (staged / record["catalog_relative_path"]).write_bytes(table)
            handoff = ("OpenLR2 v54 Windows x64\n"
                       + "Source commit: " + source_commit + "\n"
                       + "Runtime cache: " + description["cache_table"] + "\n"
                       + "Recalculated timed catalog: " + str(manifest["rows"]) + " rows\n\n" + notes).encode("utf-8-sig")
            (staged / "handoff-v54.txt").write_bytes(handoff)
            record["handoff_sha256"] = digest(handoff)
            verifier = load_module("v54_prepare_stage_verifier", HERE / "builds/verify_stage.py")
            record["prepared_stage_verification"] = verifier.verify(staged, record, complete=False)
        (game / "v54-prepare.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        require(installer.describe() == description, "v54 source changed before publishing prepared inputs")
        if args.source_commit:
            require(git(REPO, "rev-parse", "HEAD") == source_commit and not git(REPO, "status", "--porcelain"),
                    "Exact checked-out source changed during preparation")
        # Reserve only nonexistent paths. A racing writer's existing files are
        # never removed; only reservations created here are cleaned on failure.
        reservations = []
        try:
            for target in (destination, stage_destination):
                if target is not None:
                    target.mkdir()
                    reservations.append(target)
            game.rename(destination)
            reservations.remove(destination)
            if staged is not None:
                staged.rename(stage_destination)
                reservations.remove(stage_destination)
        finally:
            for target in reservations:
                target.rmdir()
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path, help="Local upstream Git repository containing the pinned commit")
    parser.add_argument("destination", type=Path, help="New prepared game source directory")
    parser.add_argument("--stage", type=Path, help="New directory for verified unchanged assets and the new catalog")
    parser.add_argument("--catalog", type=Path, default=HERE / "results/charts-v54.tsv.gz")
    parser.add_argument("--manifest", type=Path, default=HERE / "results/catalog-manifest.json")
    parser.add_argument("--handoff", type=Path, default=HERE / "인수인계.TXT")
    parser.add_argument("--source-commit", help="Require this exact checked-out 40-character revision")
    result = prepare(parser.parse_args())
    print(json.dumps({key: result[key] for key in ("version", "cache_table", "catalog_file", "catalog_rows",
                     "source_commit", "source_worktree_dirty", "windows_game_build_or_package_started")},
                     ensure_ascii=False, indent=2))
