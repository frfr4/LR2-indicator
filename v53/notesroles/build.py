"""Compile the Linux-only native feature reader and preserve its dependency hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

REPO = Path(__file__).resolve().parents[2]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("native_s", type=Path)
    p.add_argument("binary", type=Path)
    p.add_argument("provenance", type=Path)
    p.add_argument("--compare", type=Path)
    a = p.parse_args()
    native, binary = a.native_s.resolve(), a.binary.resolve()
    if binary.is_relative_to(REPO):
        raise ValueError("Diagnostic executables remain outside public Git")
    binary.parent.mkdir(parents=True, exist_ok=True)
    dependency = binary.with_suffix(".d")
    command = ["c++", "-std=c++17", "-O2", "-MMD", "-MF", str(dependency),
               "-I" + str(native / "LR2/chart_radar"), "-I" + str(native / "dep/sqlite"),
               "v53/notesroles/extract.cpp", "-l:libsqlite3.so.0", "-o", str(binary)]
    subprocess.run(command, cwd=REPO, check=True)
    items = shlex.split(dependency.read_text().replace("\\\n", " ").split(":", 1)[1])
    inputs = {}
    for entry in items:
        path = Path(entry)
        if not path.is_absolute():
            path = REPO / path
        path = path.resolve()
        if path.is_relative_to(REPO):
            key = "repository/" + path.relative_to(REPO).as_posix()
        elif path.is_relative_to(native):
            key = "native/" + path.relative_to(native).as_posix()
        else:
            raise ValueError("Unclassified build dependency: " + str(path))
        inputs[key] = sha(path)
    comparison = sha(a.compare) if a.compare else None
    result = dict(kind="Linux diagnostic feature reader", upstream_commit="09b666a9595d81a1f13126bcf1c1850afa83381b",
                  source_baseline_commit="82eae2638a42c0db131bcdb0096f54e34d65618b",
                  compiler=subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
                  binary_sha256=sha(binary), compared_binary_sha256=comparison,
                  identical_to_executed_binary=sha(binary) == comparison if comparison else None,
                  dependency_count=len(inputs), inputs=dict(sorted(inputs.items())),
                  game_or_windows_build=False, model_fits=0)
    if comparison and not result["identical_to_executed_binary"]:
        raise ValueError("Recompiled reader differs from the actually executed binary")
    a.provenance.parent.mkdir(parents=True, exist_ok=True)
    a.provenance.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: result[k] for k in ("binary_sha256", "dependency_count", "identical_to_executed_binary")}))


if __name__ == "__main__":
    main()
