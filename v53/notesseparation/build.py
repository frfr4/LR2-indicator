"""Build Linux diagnostic tools against restored S and record exact inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(native, destination, provenance):
    destination.mkdir(parents=True, exist_ok=True)
    compiler = subprocess.check_output(["c++", "--version"], text=True).splitlines()[0]
    flags = ["c++", "-std=c++17", "-O2", "-I", str(native / "LR2/chart_radar"), "-I", str(native / "dep/sqlite")]
    result = {"compiler": compiler, "upstream_commit": "09b666a9595d81a1f13126bcf1c1850afa83381b",
              "source_baseline_commit": "82eae2638a42c0db131bcdb0096f54e34d65618b", "tools": {}, "inputs": {}}
    for name in ("probe", "transform_probe"):
        source = "v53/notesseparation/" + name + ".cpp"
        executable = destination / name
        before = digest(executable) if executable.exists() else None
        subprocess.run([*flags, source, "-l:libsqlite3.so.0", "-o", str(executable)], cwd=REPO, check=True)
        dependency = subprocess.check_output([*flags, "-MM", source], cwd=REPO, text=True)
        paths = shlex.split(dependency.replace("\\\n", " ").split(":", 1)[1])
        for item in paths:
            path = Path(item)
            if not path.is_absolute():
                path = REPO / path
            path = path.resolve()
            if path.is_relative_to(native):
                key = "native/" + path.relative_to(native).as_posix()
            elif path.is_relative_to(REPO):
                key = "repository/" + path.relative_to(REPO).as_posix()
            else:
                raise ValueError("unclassified local source dependency " + str(path))
            result["inputs"][key] = digest(path)
        after = digest(executable)
        result["tools"][name] = {"sha256": after, "previous_binary_sha256": before,
                                 "previous_binary_reproduced": before == after if before else None,
                                 "source": source, "local_dependency_count": len(paths)}
    result["inputs"] = dict(sorted(result["inputs"].items()))
    provenance.parent.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"compiler": compiler, "tools": result["tools"], "inputs": len(result["inputs"])}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_s", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("provenance", type=Path)
    args = parser.parse_args()
    build(args.native_s.resolve(), args.private_output.resolve(), args.provenance.resolve())
