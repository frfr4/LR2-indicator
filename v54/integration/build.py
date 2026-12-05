"""Compile an installed-source Linux integration probe with dependency hashes."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(native: Path, destination: Path, tool: str) -> dict:
    native, destination = native.resolve(), destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source = HERE / (tool + ".cpp")
    binary = destination / tool
    compiler = os.environ.get("CXX", "c++")
    flags = [compiler, "-std=c++17", "-O2", "-I", str(native / "LR2/chart_radar"),
             "-I", str(native / "dep/sqlite")]
    dependency = subprocess.check_output([*flags, "-MM", str(source)], text=True)
    local = shlex.split(dependency.replace("\\\n", " ").split(":", 1)[1])
    inputs, locations = {}, {}
    for name in local:
        path = Path(name).resolve()
        if path.is_relative_to(native):
            key = "native/" + path.relative_to(native).as_posix()
        elif path.is_relative_to(REPO):
            key = "repository/" + path.relative_to(REPO).as_posix()
        else:
            raise ValueError("Unclassified source dependency: " + str(path))
        inputs[key] = sha(path)
        locations[key] = path
    libraries = shlex.split(os.environ.get("SQLITE_LIB", "-l:libsqlite3.so.0"))
    subprocess.run([*flags, str(source), *libraries, "-o", str(binary)], check=True)
    for name, path in locations.items():
        if sha(path) != inputs[name]:
            raise ValueError("Source changed while compiling: " + name)
    result = {"schema": "v54-integration-build-1", "tool": tool,
              "compiler": subprocess.check_output([compiler, "--version"], text=True).splitlines()[0],
              "flags": ["-std=c++17", "-O2", *libraries],
              "binary_sha256": sha(binary), "build_script_sha256": sha(Path(__file__)),
              "inputs": dict(sorted(inputs.items())), "windows_or_game_build": False}
    (destination / (tool + "-build.json")).write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--tool", choices=("product_probe", "cache_probe"), required=True)
    args = parser.parse_args()
    result = build(args.native, args.destination, args.tool)
    print(json.dumps({"tool": result["tool"], "binary_sha256": result["binary_sha256"],
                      "dependencies": len(result["inputs"]), "windows_or_game_build": False}))
