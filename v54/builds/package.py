"""Package a completed Windows v54 build after checking its native evidence.

The installed names are v54_package.py, v54_verify_stage.py, and
v54_package_handoff.txt in the prepared game directory. This program does not
build, execute the game, upload files, or overwrite an existing output folder.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
from string import Template
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ZIP_NAME = "OpenLR2_v54_Windows_x64.zip"
HANDOFF_NAME = "인수인계.TXT"
ROWS = 2640
STAGE_FILES = 154
REUSED_FILES = 150
REPOSITORY_URL = "https://github.com/frfr4/LR2-indicator"


def require(ok, why: str) -> None:
    if not ok:
        raise ValueError(why)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file_sha(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def load_verifier():
    path = HERE / "v54_verify_stage.py"
    require(path.is_file(), "The prepared v54 stage verifier is missing")
    spec = importlib.util.spec_from_file_location("v54_package_stage_verifier", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def native_evidence(folder: Path, manifest: dict) -> dict:
    evidence = {}
    for name in ("schema.json", "catalog.json", "cache-setup.json", "cache-reopen.json"):
        path = folder / name
        require(path.is_file(), "Missing Windows native evidence: " + name)
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8-sig"))
        require(type(data) is dict, "Native evidence must be a JSON object: " + name)
        evidence[name] = {"sha256": sha(raw), "result": data}

    schema = evidence["schema.json"]["result"]
    require(schema.get("version") == "v54" and
            schema.get("cache_table") == manifest["cache_table"] and
            schema.get("catalog_file") == manifest["catalog_file"] and
            type(schema.get("catalog_rows")) is int and schema["catalog_rows"] == ROWS and
            schema.get("native_schema_verified") is True,
            "Compiled native schema does not match this v54 package")
    catalog = evidence["catalog.json"]["result"]
    require(catalog.get("version") == "v54" and
            all(type(catalog.get(key)) is int for key in ("rows", "timed", "provisional", "require_local_density")) and
            catalog["rows"] == ROWS and catalog["timed"] == ROWS and catalog["provisional"] == 0 and
            0 <= catalog["require_local_density"] <= ROWS,
            "Compiled catalog did not verify all 2,640 timed rows without provisional rows")
    setup = evidence["cache-setup.json"]["result"]
    setup_flags = ("old7_rejected", "old_tsv_rejected", "non7_preserved",
                   "current_non7_precedence", "native_recalculation_matches",
                   "same_session_reselection", "gauge_metadata_matches", "old_rows_unchanged")
    require(setup.get("phase") == "setup" and setup.get("scenario") == "both" and
            all(setup.get(key) is True for key in setup_flags) and
            setup.get("summary_was_provisional") is False,
            "The Windows S/SJ cache setup verification did not pass")
    reopen = evidence["cache-reopen.json"]["result"]
    require(reopen.get("phase") == "reopen" and
            all(reopen.get(key) is True for key in
                ("no_chart_path", "native_roundtrip", "old_rows_unchanged", "non7_preserved")),
            "The Windows separate-process cache reopening verification did not pass")
    return evidence


def replace_handoff(path: Path, raw: bytes) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=".v54-handoff-", dir=path.parent)
    temporary = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(raw)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def make_zip(stage: Path, destination: Path) -> dict[str, str]:
    paths = sorted((path for path in stage.rglob("*") if path.is_file()),
                   key=lambda path: path.relative_to(stage).as_posix())
    require(len(paths) == STAGE_FILES, "Expected exactly 154 completed stage files")
    fingerprints = {}
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for path in paths:
            require(not path.is_symlink(), "A package file must not be a symlink")
            name = path.relative_to(stage).as_posix()
            raw = path.read_bytes()
            fingerprints[name] = sha(raw)
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(destination) as archive:
        names = archive.namelist()
        require(len(names) == STAGE_FILES and len(set(names)) == STAGE_FILES and
                len({name.casefold() for name in names}) == STAGE_FILES and
                set(names) == set(fingerprints), "ZIP file structure differs from the completed stage")
        require(archive.testzip() is None, "ZIP CRC verification failed")
        for name, expected in fingerprints.items():
            require(sha(archive.read(name)) == expected, "ZIP member SHA-256 differs: " + name)
        require(archive.read(HANDOFF_NAME) == (stage / HANDOFF_NAME).read_bytes(),
                "ZIP and stage handoff bytes differ")
    return fingerprints


def release_notes(record: dict) -> str:
    source = record["source_commit"]
    return f"""# OpenLR2 v54 Windows x64

현재 동결된 v54 계산 소스로 Windows x64 실행 파일과 플레이용 패키지를 만들었습니다.
Windows에서 새 카탈로그와 캐시 이전 검사를 통과했습니다. 게임 UI 실행과 실제 플레이 검증은 하지 않았습니다.

## 파일과 출처

- 패키지: `{ZIP_NAME}` ({record['zip_bytes']:,} bytes, {record['stage_files']} files)
- SHA-256: `{record['zip_sha256']}`
- 릴리스: `{record['release_tag']}`
- 소스: [{source}]({REPOSITORY_URL}/commit/{source})
- Windows 빌드와 검산: [Actions 실행]({record['run_url']})
- 패키지 작성 시각: {record['packaged_at_kst']}

## 반영 내용과 검산

- NOTES의 A/B 보조항과 공통 압력·환산 프로필·부하를 해당 Flow 동작에 귀속했습니다.
- 앞서 채택한 JACK 구절 압력 수정을 함께 설치했습니다. EASY/HARD는 S 입력과 계수를 유지합니다.
- 캐시 `{record['cache_table']}`, 새 `{record['catalog_file']}`의 timed {record['catalog_rows']:,}행을 사용합니다.
- 컴파일된 schema와 카탈로그 전행, S/SJ 7키 캐시 거부, non7 보존, native 재계산, 재선택 및 별도 프로세스 재열기를 확인했습니다.
- 기존 공통 자산 150개는 S 패키지와 바이트가 같고, 두 실행 파일의 x64 PE·새 게임 마커 및 ZIP 154파일의 CRC·SHA-256을 확인했습니다.

## 남은 한계

Qualia NOTES는 694.55→698.02로 3.47 올랐으며 2→2 흐름의 NOTES/DELAY 귀속은 미해결입니다.
JACK 전반의 과대평가나 사람의 절대 난도 정확도를 해결한 배포로 해석하면 안 됩니다.
게이지 후속 후보는 채택 기준을 통과하지 못해 설치하지 않았고, 사용자 정확도 요구도 미달입니다.

ZIP 안의 `인수인계.TXT`와 별첨 `build-record.json`에 실제 소스·실행 경로·검산 결과·체크섬을 보존했습니다.
"""


def package(args) -> dict:
    require(sys.platform == "win32", "Release packaging must run in the actual Windows build job")
    stage = args.stage.resolve()
    require(stage.is_dir(), "The completed stage directory is missing")
    output = args.output.absolute()
    require(not output.exists() and not output.is_symlink(), "Preserve existing output: " + str(output))
    require(output.parent.is_dir(), "Create the output parent before packaging")
    output = output.parent.resolve() / output.name
    require(not output.is_relative_to(stage) and not stage.is_relative_to(output),
            "Output and stage directories must not overlap")
    require(re.fullmatch(r"https://github\.com/frfr4/LR2-indicator/actions/runs/[0-9]+(?:/attempts/[0-9]+)?", args.run_url),
            "Expected this repository's actual GitHub Actions run URL")
    require(re.fullmatch(r"v54-[A-Za-z0-9][A-Za-z0-9._-]*", args.release_tag), "Invalid v54 release tag")

    manifest_raw = args.manifest.read_bytes()
    manifest = json.loads(manifest_raw.decode("utf-8-sig"))
    require(manifest.get("schema") == "v54-build-preparation-1" and manifest.get("version") == "v54" and
            manifest.get("catalog_file") == "charts-v54.tsv" and manifest.get("catalog_rows") == ROWS and
            re.fullmatch(r"radar_v54_[0-9a-f]{16}_chart", manifest.get("cache_table", "")),
            "Expected the frozen v54 source and catalog preparation manifest")
    require(re.fullmatch(r"[0-9a-f]{40}", manifest.get("source_commit", "")) and
            manifest.get("source_worktree_dirty") is False,
            "A release must come from an exact clean source commit")
    require(len(manifest["reused_files_sha256"]) == REUSED_FILES, "Expected 150 unchanged S assets")
    verifier = load_verifier()
    initial = verifier.verify(stage, manifest, complete=True)
    require(initial["stage_files"] == STAGE_FILES and initial["fixed_files_unchanged"] == REUSED_FILES,
            "The completed stage has an unexpected file count")
    evidence = native_evidence(args.evidence.resolve(), manifest)
    original_handoff = (stage / HANDOFF_NAME).read_bytes()
    require(sha(original_handoff) == manifest["handoff_sha256"], "Original handoff changed after verification")
    now = datetime.now(timezone.utc)
    packaged_at_utc = now.isoformat(timespec="seconds")
    packaged_at_kst = now.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S KST")
    context = {"source_commit": manifest["source_commit"], "run_url": args.run_url,
               "source_url": REPOSITORY_URL + "/commit/" + manifest["source_commit"],
               "release_tag": args.release_tag, "cache_table": manifest["cache_table"],
               "catalog_file": manifest["catalog_file"], "catalog_rows": ROWS,
               "catalog_sha256": manifest["catalog_tsv_sha256"], "zip_name": ZIP_NAME,
               "packaged_at_kst": packaged_at_kst,
               "local_density_rows": evidence["catalog.json"]["result"]["require_local_density"],
               "game_sha256": initial["binaries"]["OpenLR2_indicator Patched.exe"]["sha256"],
               "hand_tool_sha256": initial["binaries"]["OpenLR2HandRisk.exe"]["sha256"]}
    template = Template((HERE / "v54_package_handoff.txt").read_text(encoding="utf-8-sig"))
    handoff = template.substitute(context).encode("utf-8-sig")
    final_manifest = copy.deepcopy(manifest)
    final_manifest["handoff_sha256"] = sha(handoff)
    committed = False
    changed_handoff = False
    reserved_output = False
    published_files = []
    try:
        replace_handoff(stage / HANDOFF_NAME, handoff)
        changed_handoff = True
        final_stage = verifier.verify(stage, final_manifest, complete=True)
        with tempfile.TemporaryDirectory(prefix="v54-package-", dir=output.parent) as temporary:
            temporary = Path(temporary)
            archive_path = temporary / ZIP_NAME
            fingerprints = make_zip(stage, archive_path)
            record = {
                "schema": "v54-windows-package-1", "version": "v54",
                "source_commit": manifest["source_commit"], "source_worktree_dirty": False,
                "release_tag": args.release_tag, "run_url": args.run_url,
                "packaged_at_utc": packaged_at_utc, "packaged_at_kst": packaged_at_kst,
                "cache_table": manifest["cache_table"], "catalog_file": manifest["catalog_file"],
                "catalog_rows": ROWS, "catalog_tsv_sha256": manifest["catalog_tsv_sha256"],
                "catalog_gzip_sha256": manifest["catalog_gzip_sha256"],
                "source_package_sha256": manifest["source_package_sha256"],
                "prepared_manifest_sha256": sha(manifest_raw),
                "original_handoff_sha256": sha(original_handoff), "handoff_sha256": sha(handoff),
                "fixed_files_unchanged": REUSED_FILES, "stage_files": STAGE_FILES,
                "zip_name": ZIP_NAME, "zip_bytes": archive_path.stat().st_size,
                "zip_sha256": file_sha(archive_path), "zip_crc_and_member_sha256_verified": True,
                "binaries": final_stage["binaries"], "native_evidence": evidence,
                "initial_stage_verification": initial, "final_stage_verification": final_stage,
                "verification_manifest": {key: final_manifest[key] for key in
                    ("reused_files_sha256", "catalog_relative_path", "catalog_tsv_sha256",
                     "handoff_sha256", "cache_table", "catalog_file", "catalog_rows")},
                "stage_file_sha256": fingerprints,
                "windows_build_and_native_checks_completed": True,
                "game_ui_executed": False, "game_played": False,
                "new_gauge_coefficients_installed": False,
            }
            (temporary / (ZIP_NAME + ".sha256")).write_bytes(
                (record["zip_sha256"] + "  " + ZIP_NAME + "\n").encode("ascii"))
            (temporary / "build-record.json").write_bytes(json_bytes(record))
            (temporary / HANDOFF_NAME).write_bytes(handoff)
            (temporary / "release-notes.md").write_text(release_notes(record), encoding="utf-8", newline="\n")
            # On Windows rename never replaces an existing target. Reserve a
            # new directory only after every package check has succeeded.
            output.mkdir()
            reserved_output = True
            for path in sorted(temporary.iterdir()):
                target = output / path.name
                path.rename(target)
                published_files.append(target)
            committed = True
        return record
    finally:
        if not committed:
            if changed_handoff:
                replace_handoff(stage / HANDOFF_NAME, original_handoff)
            for path in reversed(published_files):
                path.unlink(missing_ok=True)
            if reserved_output:
                # Do not remove any unrelated file created by another writer.
                try:
                    output.rmdir()
                except OSError:
                    pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--release-tag", required=True)
    record = package(parser.parse_args())
    print(json.dumps({key: record[key] for key in
                     ("source_commit", "release_tag", "cache_table", "catalog_rows", "stage_files",
                      "zip_name", "zip_bytes", "zip_sha256", "windows_build_and_native_checks_completed",
                      "game_ui_executed", "game_played")}, ensure_ascii=False, indent=2))
