"""Compile a Linux JACK diagnostic and hash its actual local dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
REPOSITORY = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("native_s", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("provenance", type=Path)
    p.add_argument("--tool", default="chart_probe", choices=("native_path", "native_pressure", "chart_probe", "recovery_probe", "product_probe", "cache_probe"))
    args = p.parse_args()
    native = args.native_s.resolve()
    destination = args.destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source = "v53/jackcalibration/" + args.tool + ".cpp"
    binary = destination / args.tool
    previous = sha(binary) if binary.exists() else None
    flags = ["c++", "-std=c++17", "-O2", "-I", str(native / "LR2/chart_radar"),
             "-I", str(native / "dep/sqlite")]
    dependency = subprocess.check_output([*flags, "-MM", source], cwd=REPOSITORY, text=True)
    local = shlex.split(dependency.replace("\\\n", " ").split(":", 1)[1])
    inputs = {}
    for name in local:
        path = Path(name)
        if not path.is_absolute():
            path = REPOSITORY / path
        path = path.resolve()
        if path.is_relative_to(native):
            key = "native/" + path.relative_to(native).as_posix()
        elif path.is_relative_to(REPOSITORY):
            key = "repository/" + path.relative_to(REPOSITORY).as_posix()
        else:
            raise ValueError("Unclassified dependency: " + str(path))
        inputs[key] = sha(path)
    subprocess.run([*flags, source, "-l:libsqlite3.so.0", "-o", str(binary)], cwd=REPOSITORY, check=True)
    after = sha(binary)
    result = {"schema": "jack-diagnostic-build-1", "tool": args.tool,
              "compiler": subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
              "flags": ["-std=c++17", "-O2", "-l:libsqlite3.so.0"],
              "source": source, "binary_sha256": after, "previous_binary_sha256": previous,
              "previous_binary_reproduced": previous == after if previous else None,
              "build_script_sha256": sha(Path(__file__)), "native_inputs": dict(sorted(inputs.items())),
              "upstream_commit": "09b666a9595d81a1f13126bcf1c1850afa83381b",
              "source_baseline_commit": "82eae2638a42c0db131bcdb0096f54e34d65618b",
              "windows_or_game_build": False}
    args.provenance.parent.mkdir(parents=True, exist_ok=True)
    args.provenance.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"tool": args.tool, "binary_sha256": after, "dependencies": len(inputs),
                      "previous_binary_reproduced": result["previous_binary_reproduced"]}))


if __name__ == "__main__":
    main()
