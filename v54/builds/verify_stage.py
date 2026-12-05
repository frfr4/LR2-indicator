"""Verify a prepared or completed v54 stage without running the game."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def require(ok, what: str) -> None:
    if not ok:
        raise ValueError(what)


def pe(path: Path) -> bytes:
    raw = path.read_bytes()
    require(len(raw) >= 64 and raw[:2] == b"MZ", "Missing DOS header: " + path.name)
    offset, = struct.unpack_from("<I", raw, 60)
    require(64 <= offset <= len(raw) - 26 and raw[offset:offset + 6] == b"PE\0\0\x64\x86",
            "Not an x64 PE: " + path.name)
    require(struct.unpack_from("<H", raw, offset + 24)[0] == 0x20B, "Not PE32+: " + path.name)
    return raw


def verify(stage: Path, manifest: dict, complete: bool) -> dict:
    fixed = manifest["reused_files_sha256"]
    for name, expected in fixed.items():
        require(sha((stage / name).read_bytes()) == expected, "Changed original game asset: " + name)
    table = stage / manifest["catalog_relative_path"]
    require(sha(table.read_bytes()) == manifest["catalog_tsv_sha256"], "v54 catalog bytes differ")
    handoff_name = "인수인계.TXT" if complete else "handoff-v54.txt"
    require(sha((stage / handoff_name).read_bytes()) == manifest["handoff_sha256"], "Handoff bytes differ")
    expected = set(fixed) | {manifest["catalog_relative_path"], handoff_name}
    binaries = {}
    if complete:
        expected |= {"OpenLR2_indicator Patched.exe", "OpenLR2HandRisk.exe"}
        game = pe(stage / "OpenLR2_indicator Patched.exe")
        for marker in (manifest["cache_table"], manifest["catalog_file"]):
            require(marker.encode("ascii") in game, "Compiled v54 game marker missing: " + marker)
        for name in ("OpenLR2_indicator Patched.exe", "OpenLR2HandRisk.exe"):
            raw = pe(stage / name)
            binaries[name] = {"bytes": len(raw), "sha256": sha(raw)}
    actual = {path.relative_to(stage).as_posix() for path in stage.rglob("*") if path.is_file()}
    require(actual == expected, "Unexpected or missing stage files")
    require(len(actual) == len({name.casefold() for name in actual}), "Case-insensitive path collision")
    return {"schema": "v54-stage-verification-1", "complete_windows_stage": complete,
            "fixed_files_unchanged": len(fixed), "stage_files": len(actual),
            "catalog_rows": manifest["catalog_rows"], "cache_table": manifest["cache_table"],
            "binaries": binaries, "game_was_executed": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--complete", action="store_true")
    args = parser.parse_args()
    result = verify(args.stage, json.loads(args.manifest.read_text(encoding="utf-8")), args.complete)
    print(json.dumps(result, ensure_ascii=False, indent=2))
