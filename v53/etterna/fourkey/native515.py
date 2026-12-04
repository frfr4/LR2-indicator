"""동일한 4키 타건열을 공식 Etterna v0.74.4의 MinaCalc 515로 계산한다."""
import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE_SHA256 = "c80b0541e27539e2d682d9c69aacd9f3884b950fb126457cb760469245e0c4dd"
KEYS = ("pack_id", "title", "difficulty", "chart_index", "sha256", "chartkey", "timed_rows_sha256")
SKILLS = ("Overall", "Stream", "Jumpstream", "Handstream", "Stamina", "JackSpeed", "Chordjack", "Technical")


def build(source, work):
    calc = source / "src/Etterna/MinaCalc"
    files = [p for p in calc.rglob("*") if p.is_file()]
    files.append(source / "src/Etterna/Models/NoteData/NoteDataStructures.h")
    identity = hashlib.sha256()
    for path in sorted(files, key=lambda p: p.relative_to(source).as_posix()):
        identity.update(path.relative_to(source).as_posix().encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    if identity.hexdigest() != SOURCE_SHA256:
        raise ValueError("공식 515 소스의 파일 목록 또는 바이트가 다릅니다.")
    text = (calc / "MinaCalc.cpp").read_text(encoding="utf-8")
    disk_call = "\t\tulbu_in_charge->load_calc_params_from_disk(true);"
    if text.count(disk_call) != 1:
        raise ValueError("단독 빌드용 디버그 경로를 확인할 수 없습니다.")
    standalone = work / "MinaCalc.cpp"
    standalone.write_text(text.replace(disk_call, "#if !defined(STANDALONE_CALC)\n" + disk_call + "\n#endif"),
                          encoding="utf-8")
    exe = work / "mina4-515"
    subprocess.run([os.environ.get("CXX", "c++"), "-O2", "-std=c++20", "-include", "bit", "-DSTANDALONE_CALC",
                    "-DEXPECT_MINA_VERSION=515", "-I" + str(calc), str(HERE / "mina4.cpp"), str(standalone),
                    "-o", str(exe)], check=True)
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Etterna v0.74.4 소스 루트")
    parser.add_argument("--rows", type=Path, required=True, help="collect.py가 만든 scores/rows")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    with (HERE / "ratings.tsv").open(encoding="utf-8", newline="") as file:
        ratings = list(csv.DictReader(file, delimiter="\t"))
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(args.source.resolve(), Path(tmp))

        def calculate(row):
            fingerprint = row["timed_rows_sha256"]
            raw = gzip.decompress((args.rows / (fingerprint + ".tsv.gz")).read_bytes())
            if hashlib.sha256(raw).hexdigest() != fingerprint:
                raise ValueError("원래 타건 시각 SHA-256 불일치")
            process = subprocess.run([exe, "--official-1x"], input=raw, stdout=subprocess.PIPE, check=True)
            scores = process.stdout.decode("ascii").strip().split("\t")
            return [row[key] for key in KEYS] + scores

        with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
            result = list(pool.map(calculate, ratings))
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow((*KEYS, *SKILLS))
    writer.writerows(result)


if __name__ == "__main__":
    main()
