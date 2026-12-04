"""고정된 upstream과 P 워크플로의 소스 설치 순서로 계산 검증용 S 사본을 만든다."""
import argparse
import base64
import gzip
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[2]
UPSTREAM = "09b666a9595d81a1f13126bcf1c1850afa83381b"
PAYLOAD = "ffbb09c0773a6a8c4cd2bdf2dc37091a458d31a2"
CACHE = "radar_v53s_11f9f99114b3356a_chart"


def run(*args, cwd, data=None):
    subprocess.run(args, cwd=cwd, input=data, check=True,
                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"})


def restore(base, destination):
    # archive와 clone은 git 객체를 읽는다. 기준 사본의 미커밋 변경을 건드리지 않는다.
    run("git", "cat-file", "-e", UPSTREAM + "^{commit}", cwd=base)
    run("git", "cat-file", "-e", PAYLOAD + "^{commit}", cwd=REPO)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix="restore-s-") as name:
        tmp = Path(name)
        root = tmp / "OpenLR2"
        payload = tmp / "payload"
        payload.mkdir()
        run("git", "clone", "-q", "--no-checkout", str(base), str(root), cwd=tmp)
        run("git", "checkout", "-q", "--detach", UPSTREAM, cwd=root)
        archive = tmp / "payload.tar"
        run("git", "archive", "--output", str(archive), PAYLOAD, cwd=REPO)
        with tarfile.open(archive) as files:
            files.extractall(payload, filter="data")

        def patch(data):
            run("git", "apply", "--ignore-space-change", "--whitespace=nowarn", "-", cwd=root, data=data)

        def install(path, *args):
            run(sys.executable, str(path), *args, cwd=root)

        workflow = (payload / ".github/workflows/OpenLR2-native.yml").read_text(encoding="utf-8")
        chunks = re.findall(r"Add-Content -Encoding ascii indicator\.patch\.b64 '([A-Za-z0-9+/=]+)'", workflow)
        if not chunks:
            raise ValueError("이전 워크플로에서 indicator.patch를 찾을 수 없습니다.")
        patch(gzip.decompress(base64.b64decode("".join(chunks), validate=True)))
        # v48의 검산기가 사용하는 v34까지의 패치 순서를 그대로 따른다.
        sys.path.insert(0, str(payload / "v48"))
        from rebuild import PATCHES
        for name in PATCHES:
            path = payload / name
            if path.suffix == ".zip":
                with ZipFile(path) as files:
                    member, = [f for f in files.namelist() if f.endswith(".patch")]
                    patch(files.read(member))
            else:
                patch(path.read_bytes())

        tests = root / "LR2/chart_radar/tests"
        for version in (37, 40, 41):
            with ZipFile(payload / f"RadarV{version}.zip") as files:
                for member in files.namelist():
                    if member.startswith("LR2/"):
                        files.extract(member, root)
                if version == 37:
                    for name in ("catalog_check.cpp", "layout_controls.cpp"):
                        (tests / name).write_bytes(files.read("tests/" + name))
                if version == 40:
                    (tests / "v40_catalog_check.cpp").write_bytes(files.read("tests/catalog_check.cpp"))
        install(payload / "v42/install.py", ".")
        shutil.copyfile(payload / "v42/verify.cpp", tests / "v42-verify.cpp")
        patch((payload / "v43/tech.patch").read_bytes())
        for version in (44, 45, 46, 47):
            install(payload / f"v{version}/install.py", ".")
            if version == 44:
                shutil.copyfile(payload / "v44/controls.cpp", tests / "tech_check.cpp")
        for version in (49, 50, 51, 52):
            install(payload / f"v{version}/install.py")
            if version == 51:
                patch((payload / "v51/render.patch").read_bytes())
        for script in ("risk/install", "windows/install", "range/install", "open/install",
                       "returns/install_o", "cadence/install_p", "tempo/install_q",
                       "balance/install_r", "fingering/install_s"):
            install(REPO / "v53" / (script + ".py"), str(root))
        catalog = (root / "LR2/chart_radar/catalog.hpp").read_text(encoding="utf-8")
        if CACHE not in catalog or '"charts-v53s.tsv"' not in catalog:
            raise ValueError("S 캐시 및 카탈로그 식별자가 다릅니다.")
        # 대상 경로 생성권을 먼저 확보해 기존 폴더와 동시 실행 결과를 보호한다.
        destination.mkdir()
        root.rename(destination)
    print(f"{destination}  {CACHE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="지정 원본 커밋이 있는 로컬 Git 저장소")
    parser.add_argument("destination", type=Path, help="새 S 사본을 만들 위치")
    args = parser.parse_args()
    destination = args.destination.absolute()
    if destination.exists() or destination.is_symlink():
        parser.error("이미 존재하는 대상입니다. 새 경로를 지정하세요.")
    restore(args.base.resolve(), destination)
