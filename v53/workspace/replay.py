"""격리된 비공개 사본에서 v53U 고정 후보를 재현한다. Linux용 독립 실행 프로그램."""
import argparse
from contextlib import redirect_stdout
import fcntl
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from verify_inputs import verify

BASE = "baea87e8f01c636ee8ae21d02297590e844baba1"
REPO = Path(__file__).resolve().parents[2]
INPUTS = ["entries.json", "mapping.json", "universe.tsv", "observations.zip"]
PREPARED = ["clocks", "rich.tsv", "live.tsv", "rtrace.tsv", "qold.tsv", "s_hands.tsv",
            "sequence_s.tsv", "s_inputs.npz", "s_skill_easy.npz", "s_skill_hard.npz",
            "auxiliary.tsv", *[f"s_aux_{fold}.npz" for fold in range(-1, 5)]]


def sha(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
        return digest.hexdigest()


def run(inputs, source, runs, fresh_speed):
    verify(inputs, False)
    for parent in (runs, *runs.parents):
        git = parent / ".git"
        if parent == REPO or git.is_file() or (git / "HEAD").exists():
            raise ValueError("계산 폴더는 Git 저장소 밖에 두세요.")
    headers = source / "LR2/chart_radar"
    catalog = (headers / "catalog.hpp").read_text(encoding="utf-8")
    if "radar_v53s_11f9f99114b3356a_chart" not in catalog or (headers / "gauge_u.hpp").exists():
        raise ValueError("복원한 S 소스 경로를 확인하세요.")
    header_files = [p for p in headers.rglob("*") if p.is_file()]
    header_files.append(source / "dep/sqlite/sqlite3.h")
    identity = {
        "baseline": BASE,
        "inputs": {name: sha(inputs / name) for name in INPUTS},
        "headers": {str(p.relative_to(source)): sha(p) for p in sorted(header_files)},
        "python": sys.version,
        "packages": {name: version(name) for name in
                     ("numpy", "scipy", "scikit-learn", "joblib", "threadpoolctl")},
        "cxx": subprocess.check_output(["c++", "--version"], text=True).splitlines()[0],
        "sqlite": os.environ.get("SQLITE_LIB", "-lsqlite3"), "fresh_speed": fresh_speed,
        "runner": sha(Path(__file__)),
    }
    content = json.dumps(identity, sort_keys=True, indent=2).encode()
    job = runs / hashlib.sha256(content).hexdigest()
    job.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (job / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = job / "identity.json"
        if state.exists():
            if state.read_bytes() != content:
                raise ValueError("기존 작업의 입력 또는 소스 식별자가 다릅니다.")
        else:
            if set(job.iterdir()) != {job / "run.lock"}:
                raise ValueError("식별자가 없는 기존 작업 폴더입니다.")
            atomic(state, content)
        for name in INPUTS:
            path = job / name
            if not path.exists() and not path.is_symlink():
                path.symlink_to(inputs / name)
            if sha(path) != identity["inputs"][name]:
                raise ValueError("연결된 입력 파일이 달라졌습니다. " + name)
        attempt = Path(tempfile.mkdtemp(dir=job, prefix="attempt-"))
        print("비공개 계산", job, "\n이번 실행 로그", attempt / "replay.log", flush=True)
        with (attempt / "replay.log").open("a", buffering=1) as log:
            with redirect_stdout(log):
                export = attempt / "source"
                export.mkdir()
                # 평가 코드가 계수와 결과표를 쓰므로 매 시도에 독립된 소스 사본을 둔다.
                with tempfile.TemporaryFile(dir=attempt) as archive:
                    subprocess.run(["git", "archive", BASE], cwd=REPO, stdout=archive, check=True)
                    archive.seek(0)
                    subprocess.run(["tar", "-xf", "-", "-C", export], stdin=archive, check=True)
                env = dict(os.environ, OPENLR2=str(source), REPEAT_SEARCH="0",
                           RECOMPUTE_SPEED=str(int(fresh_speed)), PYTHONDONTWRITEBYTECODE="1",
                           PYTHONOPTIMIZE="0",
                           PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
                def execute(script, *options):
                    subprocess.run(["bash", export / "v53" / script, *options], cwd=job, env=env,
                                   stdout=log, stderr=subprocess.STDOUT, check=True)

                checkpoint = job / "prepared.json"
                if checkpoint.exists():
                    expected = json.loads(checkpoint.read_text())
                    if expected != {name: sha(job / name) for name in PREPARED}:
                        raise ValueError("중간 계산 체크섬이 달라졌습니다. 별도 계산 폴더를 사용하세요.")
                    print("검증된 중간 계산을 재사용합니다.")
                else:
                    execute("rounds/prepare.sh")
                    atomic(checkpoint, json.dumps({n: sha(job / n) for n in PREPARED}).encode())
                execute("generalize/run.sh", "--prepared")
                print("고정 U 재현 완료")
        print("결과", export / "v53/generalize/results", flush=True)


def atomic(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(content)
    os.replace(stream.name, path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="검증한 비공개 원자료 폴더")
    parser.add_argument("source", type=Path, help="복원한 S 소스")
    parser.add_argument("runs", type=Path, help="저장소 밖의 비공개 계산 폴더")
    parser.add_argument("--fresh-speed", action="store_true", help="실제 차분의 98/100/102%% 배속 재계산")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        run(args.inputs.resolve(), args.source.resolve(), args.runs.resolve(), args.fresh_speed)
    except BlockingIOError:
        parser.exit(1, "같은 계산이 이 폴더에서 실행 중입니다.\n")
