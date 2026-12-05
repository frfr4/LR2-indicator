"""Install the verified v54 runtime into an exact restored S source tree.

All changed files are staged and checked before the target is written. Repeating
the same installation verifies every installed byte. This never builds Windows,
starts a workflow, or promotes a previous catalog by renaming it.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PARENT_CACHE = "radar_v53s_11f9f99114b3356a_chart"
CATALOG_FILE = "charts-v54.tsv"
MANIFEST = "LR2/chart_radar/v54-install.json"
BASELINE = {
    "LR2/chart_radar/tempo_q.hpp": "ead3963012824df866a4e593febc2d7c93c98c72bd344f5e71a2e142b19573e1",
    "LR2/chart_radar/catalog.hpp": "9272847d82179d019dc79bc17d63a47ec70eb684887ed39ffed1fafc03add2a8",
    "LR2/chart_radar/tests/v47_runtime_check.cpp": "7ffb4f4dac4f182cbfa72e36ec9a2d6651d4896d169af0e47712f328cd8ff78a",
    "LR2/chart_radar/sections.hpp": "6e1f6f711d52254af255f9d74c5243853d51012a2d137dbf28a2bb995282f581",
    "LR2/chart_radar/model44.hpp": "3d0ad71fe2fde8cf2783e234e605f0145d7000abfa1d4e34d759c6b9e11a36ce",
    "LR2/chart_radar/hands_s.hpp": "e5e628cf4ab739d849c308b9b5b8dd7427223bbee00f9b0394199278a0272c9b",
}
RUNTIME_HEADERS = ("notes_display.hpp",)


def normalized(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def jack_installer():
    path = REPO / "v53/jackcalibration/install.py"
    spec = importlib.util.spec_from_file_location("v54_parent_jack_install", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fingerprint():
    parent = jack_installer()
    h = hashlib.sha256(PARENT_CACHE.encode())
    h.update(parent.fingerprint().encode())
    for path in (HERE / "install.py", HERE / "notes/native.patch",
                 *(HERE / "notes" / name for name in RUNTIME_HEADERS)):
        h.update(path.relative_to(REPO).as_posix().encode() + b"\0")
        h.update(normalized(path))
    return h.hexdigest()[:16]


def cache_table():
    return "radar_v54_" + fingerprint() + "_chart"


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Pinned source replacement is ambiguous: " + old[:100])
    return text.replace(old, new, 1)


def update_catalog(text, old_jack_cache):
    text = text.replace(old_jack_cache, cache_table())
    text = replace_once(text, '"charts-v53sj.tsv"', '"' + CATALOG_FILE + '"')
    anchor = '        auto v53sModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=\'radar_v53s_11f9f99114b3356a_chart\'");'
    keep_jack_modes = (
        '        auto v53sjModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type=\'table\' AND name=\''
        + old_jack_cache + '\'");\n'
        '        if(sqlite3_step(v53sjModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM '
        + old_jack_cache + ' WHERE mode<>7",entries);\n')
    text = replace_once(text, anchor, keep_jack_modes + anchor)
    # A new model accepts only actually recomputed timed catalog rows. Defer
    # poor-map insertion as well, so a rejected summary leaves no side effects.
    text = replace_once(text,
        'PoorMap* losses=nullptr,bool old=true) {',
        'PoorMap* losses=nullptr,bool old=true,bool requireTimed=false) {')
    text = replace_once(text,
        '                int cents;double hard;\n',
        '                std::optional<int> verifiedLoss;\n                int cents;double hard;\n')
    text = replace_once(text,
        '                    losses->emplace(id,cents);',
        '                    verifiedLoss=cents;')
    text = replace_once(text,
        '                if(!old && (in>>source))entry.provisional=(source=="summary");\n                dest.emplace(id,entry);',
        '                if(!old && (in>>source))entry.provisional=(source=="summary");\n'
        '                if(requireTimed && source!="timed")continue;\n'
        '                if(verifiedLoss)losses->emplace(id,*verifiedLoss);\n'
        '                dest.emplace(id,entry);')
    text = replace_once(text,
        'readTable(path.parent_path()/"' + CATALOG_FILE + '",entries,&poor,false);',
        'readTable(path.parent_path()/"' + CATALOG_FILE + '",entries,&poor,false,true);')
    return text


def describe():
    return {"version": "v54", "cache_table": cache_table(),
            "catalog_file": CATALOG_FILE, "catalog_policy": "recomputed timed rows only",
            "gauge_model": "unchanged S", "windows_build_started": False}


def install(root):
    root = Path(root).resolve()
    manifest = root / MANIFEST
    if manifest.exists():
        record = json.loads(manifest.read_text(encoding="utf-8"))
        if record["cache_table"] != cache_table():
            raise ValueError("A different v54 source is already installed; use a fresh S copy")
        for name, expected in record["installed_sha256"].items():
            if digest(normalized(root / name)) != expected:
                raise ValueError("Installed file was modified; preserve it: " + name)
        return False
    for name, expected in BASELINE.items():
        if digest(normalized(root / name)) != expected:
            raise ValueError("Expected exact restored S source: " + name)

    with tempfile.TemporaryDirectory(prefix="v54-stage-", dir=root.parent) as name:
        stage = Path(name)
        for relative in BASELINE:
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(normalized(root / relative))
        parent = jack_installer()
        parent.install(stage)
        patch = normalized(HERE / "notes/native.patch")
        subprocess.run(["git", "apply", "--check", "--ignore-space-change", "-"],
                       cwd=stage, input=patch, check=True)
        subprocess.run(["git", "apply", "--ignore-space-change", "-"],
                       cwd=stage, input=patch, check=True)
        radar = stage / "LR2/chart_radar"
        for header in RUNTIME_HEADERS:
            (radar / header).write_bytes(normalized(HERE / "notes" / header))
        catalog = radar / "catalog.hpp"
        catalog.write_text(update_catalog(catalog.read_text(), parent.cache_table()), encoding="utf-8")
        test = radar / "tests/v47_runtime_check.cpp"
        test_source = test.read_text().replace('"charts-v53sj.tsv"', '"' + CATALOG_FILE + '"')
        test_source = replace_once(test_source, '0 0 0 15.00 -1.00\\n', '0 0 0 15.00 -1.00 timed\\n')
        test.write_text(test_source, encoding="utf-8")
        # Windows SDK defines near as an empty macro. Only a local identifier
        # changes here; the measured S hand equations and coefficients do not.
        hands = radar / "hands_s.hpp"
        source, count = re.subn(rb"\bnear\b", b"adjacentFingerSwap", hands.read_bytes())
        if count != 2:
            raise ValueError("Unexpected S Windows macro-collision site count")
        hands.write_bytes(source)

        files = {p.relative_to(stage).as_posix(): p.read_bytes()
                 for p in stage.rglob("*") if p.is_file()}
        for relative in files:
            if relative not in BASELINE and (root / relative).exists():
                raise FileExistsError("Unrecognized runtime helper; preserve it: " + relative)
        record = {**describe(), "parent_cache": PARENT_CACHE,
                  "baseline_sha256": BASELINE,
                  "installed_sha256": {key: digest(raw) for key, raw in sorted(files.items())}}
        # Validation above completes before changing any target file.
        for relative in files:
            target = root / relative
            temporary = target.with_name(target.name + ".v54-installing")
            if temporary.exists():
                raise FileExistsError("Existing interrupted write: " + str(temporary))
        for relative, raw in files.items():
            target = root / relative
            temporary = target.with_name(target.name + ".v54-installing")
            temporary.write_bytes(raw)
            temporary.replace(target)
        manifest.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("restored_s", type=Path, nargs="?")
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    if args.describe:
        print(json.dumps(describe(), ensure_ascii=False, indent=2))
    elif args.restored_s is None:
        parser.error("Supply a restored S source directory or --describe")
    else:
        changed = install(args.restored_s)
        print(json.dumps({**describe(), "source_changed": changed}, ensure_ascii=False, indent=2))
