"""Apply the JACK pressure candidate to a separate restored S source tree.

This only edits source files. It does not start a game/Windows build, change
the shipping S package, run a workflow, or generate a catalog from stale scores.
"""
import argparse
import hashlib
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
PARENT_CACHE = "radar_v53s_11f9f99114b3356a_chart"
BASELINE = {
    "LR2/chart_radar/tempo_q.hpp": "ead3963012824df866a4e593febc2d7c93c98c72bd344f5e71a2e142b19573e1",
    "LR2/chart_radar/catalog.hpp": "9272847d82179d019dc79bc17d63a47ec70eb684887ed39ffed1fafc03add2a8",
    "LR2/chart_radar/tests/v47_runtime_check.cpp": "7ffb4f4dac4f182cbfa72e36ec9a2d6651d4896d169af0e47712f328cd8ff78a",
}


def normalized(path):
    return Path(path).read_bytes().replace(b"\r\n", b"\n")


def scope_source():
    text = normalized(HERE / "recovery_pressure.hpp").decode()
    start = text.index("namespace chart_radar::v53::jack_recovery {")
    end = text.index("template<class Rows>\ndouble measure(", start)
    return ("#pragma once\n"
            "// Implementation companion included by tempo_q.hpp after Contact.\n"
            "// Extracted verbatim from the evaluated recovery_pressure.hpp scope.\n"
            + text[start:end] + "}\n").encode()


def fingerprint():
    h = hashlib.sha256(PARENT_CACHE.encode())
    h.update(scope_source())
    for name in ("native.patch", "install.py"):
        h.update(normalized(HERE / name))
    return h.hexdigest()[:16]


def cache_table():
    return "radar_v53sj_" + fingerprint() + "_chart"


def install(root):
    root = Path(root).resolve()
    patch = normalized(HERE / "native.patch").replace(b"v53sj_SOURCE", ("v53sj_" + fingerprint()).encode())
    helper = root / "LR2/chart_radar/jack_recovery_scope.inl"
    expected = scope_source()
    catalog = root / "LR2/chart_radar/catalog.hpp"
    if cache_table().encode() in normalized(catalog):
        if not helper.exists() or helper.read_bytes() != expected:
            raise ValueError("Existing candidate helper differs; preserve that source tree")
        subprocess.run(["git", "apply", "--reverse", "--check", "--ignore-space-change", "-"],
                       cwd=root, input=patch, check=True)
        return False
    if helper.exists():
        raise FileExistsError("Unrecognized candidate helper; preserve that source tree")
    for name, expected_hash in BASELINE.items():
        actual = normalized(root / name)
        if hashlib.sha256(actual).hexdigest() != expected_hash:
            raise ValueError("Expected pinned S source: " + name)
    subprocess.run(["git", "apply", "--check", "--ignore-space-change", "-"],
                   cwd=root, input=patch, check=True)
    for name in BASELINE:
        (root / name).write_bytes(normalized(root / name))
    subprocess.run(["git", "apply", "--ignore-space-change", "-"],
                   cwd=root, input=patch, check=True)
    helper.write_bytes(expected)
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("restored_s_copy", type=Path)
    args = parser.parse_args()
    changed = install(args.restored_s_copy)
    print({"source_changed": changed, "cache_table": cache_table(),
           "catalog_file": "charts-v53sj.tsv", "windows_build": False})
