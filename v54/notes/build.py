"""Compile NOTES diagnostics or installed-game checks and record source hashes."""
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


def main(args):
    native, output = args.native.resolve(), args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    target = "installed_check" if args.installed else args.target
    source = HERE / (target + ".cpp")
    flags = ["c++", "-std=c++17", "-O2", "-I", str(native / "LR2/chart_radar"),
             "-I", str(native / "dep/sqlite")]
    subprocess.run([*flags, str(source), "-l:libsqlite3.so.0", "-o", str(output)], check=True)
    dependencies = subprocess.check_output([*flags, "-MM", str(source)], text=True)
    files = shlex.split(dependencies.replace("\\\n", " ").split(":", 1)[1])
    hashes = {}
    for file in files:
        path = Path(file).resolve()
        if path.is_relative_to(native):
            key = "native/" + path.relative_to(native).as_posix()
        elif path.is_relative_to(REPO):
            key = "repository/" + path.relative_to(REPO).as_posix()
        else:
            raise ValueError("unclassified dependency " + str(path))
        hashes[key] = digest(path)
    provenance = dict(compiler=subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
        source=str(source.relative_to(REPO)), installed=args.installed,
        binary_sha256=digest(output), dependency_sha256=dict(sorted(hashes.items())))
    args.provenance.parent.mkdir(parents=True, exist_ok=True)
    args.provenance.write_text(json.dumps(provenance, indent=2) + "\n")
    print(json.dumps(dict(binary_sha256=provenance["binary_sha256"], dependencies=len(hashes),
                         installed=args.installed)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("provenance", type=Path)
    parser.add_argument("--installed", action="store_true")
    parser.add_argument("--target", choices=("probe", "event_probe", "isolation", "event_isolation", "trace"), default="probe")
    main(parser.parse_args())
