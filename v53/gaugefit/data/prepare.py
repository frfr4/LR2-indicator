"""Reconstruct the original S inputs in a private directory, with stage hashes.

This restores measurements and the existing family-isolated auxiliary-label
procedure. It does not select or fit a new gauge candidate.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


REPO = Path(__file__).resolve().parents[3]
V53 = REPO / "v53"
INPUTS = ("universe.tsv", "entries.json", "observations.zip", "mapping.json")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("prepared", type=Path)
    parser.add_argument("--skip-auxiliary", action="store_true")
    args = parser.parse_args()
    inputs, source, prepared = (p.resolve() for p in (args.inputs, args.source, args.prepared))
    if REPO == prepared or REPO in prepared.parents:
        raise ValueError("Prepared data must remain outside the public repository")
    os.umask(0o077)
    prepared.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(V53 / "workspace"))
    from verify_inputs import verify
    verify(inputs, False)
    header = source / "LR2/chart_radar"
    relevant = [p for p in header.rglob("*") if p.is_file()]
    identity = {
        "inputs": {name: sha(inputs / name) for name in INPUTS},
        "headers": {str(p.relative_to(source)): sha(p) for p in sorted(relevant)},
        "runner": sha(Path(__file__)),
        "compiler": subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
        "python": sys.version,
    }
    state_path = prepared / "prepare-checkpoint.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state["identity"] != identity:
            raise ValueError("Prepared identity changed; choose a new private directory")
        for stage in state["completed"].values():
            for name, expected in stage.items():
                if sha(prepared / name) != expected:
                    raise ValueError("Prepared checkpoint checksum mismatch: " + name)
    else:
        state = {"identity": identity, "completed": {}}
        atomic_json(state_path, state)
    for name in INPUTS:
        path = prepared / name
        if not path.exists():
            path.symlink_to(inputs / name)
        if sha(path) != identity["inputs"][name]:
            raise ValueError("Input link mismatch: " + name)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", OPENBLAS_NUM_THREADS="1",
               OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENLR2=str(source))
    logs = prepared / "logs"
    logs.mkdir(exist_ok=True)

    def run(cmd, name, output=None):
        with (logs / (name + ".log")).open("ab") as log:
            if output is None:
                subprocess.run(cmd, cwd=prepared, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
            else:
                temp = prepared / (output + ".tmp")
                with temp.open("wb") as target:
                    subprocess.run(cmd, cwd=prepared, env=env, stdout=target, stderr=log, check=True)
                temp.replace(prepared / output)

    def finish(name, outputs):
        state["completed"][name] = {n: sha(prepared / n) for n in outputs}
        atomic_json(state_path, state)
        print("completed", name, flush=True)

    if "clocks" not in state["completed"]:
        run([sys.executable, "-B", V53 / "cadence/clocks.py"], "clocks", "clocks")
        if sha(prepared / "clocks") != "848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7":
            raise ValueError("Original-clock reconstruction differs from the preserved input")
        finish("clocks", ["clocks"])
    if "live" not in state["completed"]:
        data = gzip.decompress((V53 / "rounds/results/speed_input.tsv.gz").read_bytes())
        if hashlib.sha256(data).hexdigest() != "6619ef45e0bc4dd24bb48f5ba83e52089473655ab18ccac70131ee5c632354ad":
            raise ValueError("Preserved speed input checksum differs")
        (prepared / "live.tsv").write_bytes(data)
        finish("live", ["live.tsv"])
    native = prepared / "native-tools"
    native.mkdir(exist_ok=True)
    for name, cpp, flags in [
        ("rich", V53 / "tempo/curve.cpp", ["-DDEBT_TEST"]),
        ("rtrace", V53 / "balance/trace.cpp", []),
        ("s_hands", V53 / "fingering/hands.cpp", []),
        ("sequence_s", V53 / "fingering/sequence.cpp", []),
    ]:
        if name in state["completed"]:
            continue
        # A private copy makes quoted header includes resolve to the installed
        # calculation source rather than the research directory's template.
        private_cpp = native / cpp.name
        private_cpp.write_bytes(cpp.read_bytes())
        binary = native / name
        cmd = ["c++", "-std=c++17", "-O2", "-I" + str(header),
               "-I" + str(source / "dep/sqlite"), str(private_cpp), *flags,
               os.environ.get("SQLITE_LIB", "-l:libsqlite3.so.0"), "-o", str(binary)]
        run(cmd, name + "-compile")
        temporary = prepared / (name + ".tsv.tmp")
        with (prepared / "clocks").open("rb") as clock, temporary.open("wb") as target, (logs / (name + ".log")).open("ab") as log:
            subprocess.run([binary], stdin=clock, stdout=target, stderr=log, env=env, check=True)
        temporary.replace(prepared / (name + ".tsv"))
        finish(name, [name + ".tsv"])
    if "qold" not in state["completed"]:
        run([sys.executable, "-B", V53 / "balance/table_r.py", "--prepare"], "qold")
        finish("qold", ["qold.tsv"])
    if "s_inputs" not in state["completed"]:
        run([sys.executable, "-B", V53 / "fingering/training.py"], "s_inputs")
        finish("s_inputs", ["s_inputs.npz"])
    if not args.skip_auxiliary and "auxiliary" not in state["completed"]:
        env["PYTHONPATH"] = str(V53 / "fingering")
        script = "from pathlib import Path; import players_fit,training; training.OUT=Path.cwd(); players_fit.main()"
        run([sys.executable, "-B", "-c", script], "auxiliary")
        finish("auxiliary", ["s_skill_easy.npz", "s_skill_hard.npz", "auxiliary.tsv",
                             *[f"s_aux_{fold}.npz" for fold in range(-1, 5)]])


if __name__ == "__main__":
    main()
