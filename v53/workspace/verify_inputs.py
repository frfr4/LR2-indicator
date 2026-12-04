"""S/U 재현 입력을 검증하고 요청 시 원본 측정 ZIP에서 universe.tsv를 복원한다."""

import argparse
import hashlib
import json
import os
import tempfile
import zipfile
from pathlib import Path


V53 = Path(__file__).resolve().parents[1]
MANIFEST = V53 / "risk/results/source-artifacts.json"
HASHES = {
    "entries.json": "d351121265bb0f726811b85f6c0054cc9199f15de625436648a61a95f943fbb7",
    "mapping.json": "9c7fb867cf4b4403a082b1124cbab6b95a0929155e3b7175569747c5725fa737",
    "observations.zip": "46c151f5536f8c0e2ca2702003e229a712e81bfb3df81bd26e0a7018d08db945",
}
UNIVERSE = "58bdf42ad93cc6d6693f59725837d4ce33d728a52d5643ed30998681f4e0b313"


def check(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} SHA-256 불일치")


def publish_universe(destination, rows):
    data = b"".join(sorted(rows))
    if len(rows) != 6238 or hashlib.sha256(data).hexdigest() != UNIVERSE:
        raise ValueError("조립된 universe.tsv의 행 수 또는 SHA-256 불일치")
    if destination.exists():
        check(destination, UNIVERSE)
        return
    temp = tempfile.NamedTemporaryFile(dir=destination.parent, delete=False)
    name = Path(temp.name)
    try:
        with temp:
            temp.write(data)
        try:
            os.link(name, destination)
        except FileExistsError:
            check(destination, UNIVERSE)
    finally:
        name.unlink()


def verify(path, assemble):
    if not path.is_dir():
        raise ValueError("비공개 입력 폴더를 찾을 수 없습니다")
    for parent in (path, *path.parents):
        git = parent / ".git"
        if parent == V53.parent or git.is_file() or (git / "HEAD").exists():
            raise ValueError("Git 저장소 밖의 비공개 입력 폴더를 지정하세요")
    for filename, expected in HASHES.items():
        check(path / filename, expected)

    destination = path / "universe.tsv"
    if destination.exists():
        check(destination, UNIVERSE)
    elif not assemble:
        raise ValueError("universe.tsv가 없습니다. 측정 ZIP 12개를 준비하고 --assemble을 사용하세요")

    artifacts = json.loads(MANIFEST.read_text(encoding="utf-8"))
    rows = []
    checked = 0
    for item in artifacts:
        archive = path / "artifacts" / (item["name"] + ".zip")
        if not assemble and not archive.exists():
            continue
        check(archive, item["digest"].removeprefix("sha256:"))
        checked += 1
        if assemble:
            with zipfile.ZipFile(archive) as source:
                rows.extend(source.read("features.tsv").splitlines(keepends=True))

    if assemble:
        publish_universe(destination, rows)
    print(f"입력 4개 SHA-256 일치 · universe.tsv 6,238행 · 원본 측정 ZIP {checked}/{len(artifacts)}개 검증")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, help="Git 저장소 밖의 비공개 입력 폴더")
    parser.add_argument("--assemble", action="store_true", help="측정 ZIP 12개로 universe.tsv 조립·대조")
    args = parser.parse_args()
    try:
        verify(args.inputs.resolve(), args.assemble)
    except (OSError, ValueError, zipfile.BadZipFile, KeyError) as exc:
        parser.exit(1, f"복원 검사 실패 · {exc}\n")
