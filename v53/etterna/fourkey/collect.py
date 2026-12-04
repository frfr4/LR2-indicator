"""공개 4키 원본에서 chartkey, 상대 타건 시각과 Etterna 527의 1.0x MSD를 계산한다."""
import argparse
import csv
import gzip
import hashlib
import json
import os
import struct
import subprocess
from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from importlib.metadata import version
from itertools import groupby
from pathlib import Path
from tempfile import NamedTemporaryFile

import simfile
from simfile.notes import NoteData
from simfile.timing import BeatValues, TimingData, timing_source
from simfile.timing.engine import TimingEngine

HERE = Path(__file__).resolve().parent
AXES = ["Overall", "Stream", "Jumpstream", "Handstream", "Stamina", "JackSpeed", "Chordjack", "Technical"]
SOURCE_FIELDS = ["pack_id", "mirror", "member", "path", "sha256"]
FIELDS = SOURCE_FIELDS + ["title", "artist", "chart_index", "difficulty", "description", "meter",
                          "chartkey", "rows", "timed_rows_sha256", "timed_rows_file", "quantized_beats",
                          "duration_seconds"] + AXES + ["primary"]
# Etterna NoteTypes.h의 TapNoteType. 롤 헤드도 HoldHead이고 종점은 레인 맵에 없다.
NOTE_TYPES = {"1": 1, "2": 2, "4": 2, "M": 4, "L": 5, "K": 6, "F": 7}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def float32(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def timed_chart(song, chart):
    timing = TimingData(song, chart)
    engine = TimingEngine(timing)
    fake_tags = BeatValues.from_str(timing_source(song, chart).get("FAKES"))
    fakes = [(f.beat, f.beat + Fraction(f.value)) for f in fake_tags]
    bpms = sorted((b.beat, float32(b.value)) for b in timing.bpms)
    bpm_beats, bpm_values = zip(*bpms)
    chart_hash = hashlib.sha1()
    rows = []
    origin = None
    for beat, notes in groupby(NoteData(chart), key=lambda note: note.beat):
        lanes = [0] * 4
        for note in notes:
            value = note.note_type.value
            if value == "3":
                continue
            if value not in NOTE_TYPES or note.column >= 4 or note.player:
                raise ValueError(f"지원하지 않는 4키 셀 {note}")
            lanes[note.column] = NOTE_TYPES[value]
        if not any(lanes):
            continue
        # 이 수집본은 모두 48행/박에 정확히 놓인다. 다른 세분의 임의 양자화를 피한다.
        if (beat * 48).denominator != 1:
            raise ValueError(f"Etterna의 48행/박 격자 밖의 노트 {beat}")
        if not engine.hittable(beat) or any(start <= beat < end for start, end in fakes):
            continue
        bpm = bpm_values[max(0, bisect_right(bpm_beats, beat) - 1)]
        suffix = int(float32(bpm + float32(0.374643)))
        chart_hash.update(("".join(map(str, lanes)) + str(suffix)).encode("ascii"))

        seconds = float32(engine.time_at(beat))
        if origin is None:
            origin = seconds
        mask = sum(1 << lane for lane, value in enumerate(lanes) if value in (1, 2))
        if mask:
            rows.append((float32(seconds - origin), mask))
    return "X" + chart_hash.hexdigest(), rows


def save_rows(directory, raw):
    digest = sha256(raw)
    path = directory / (digest + ".tsv.gz")
    if not path.is_file():
        with NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(gzip.compress(raw, compresslevel=3, mtime=0))
        os.replace(tmp.name, path)
    return digest, path


def calculate(job):
    source, output, runner = job
    path = Path(source["path"])
    if sha256(path.read_bytes()) != source["sha256"]:
        raise ValueError(f"원본 SHA-256 불일치 {path}")
    song = simfile.open(str(path))
    charts, empty = [], []
    for index, chart in enumerate(song.charts):
        if chart.stepstype.lower() != "dance-single":
            continue
        key, rows = timed_chart(song, chart)
        if not rows:
            empty.append({**source, "chart_index": index, "difficulty": chart.difficulty, "rows": 0})
            continue
        raw = "".join(f"{seconds:.9g}\t{mask}\n" for seconds, mask in rows).encode("ascii")
        digest, rows_path = save_rows(output / "rows", raw)
        result = subprocess.run([runner, "--official-1x"], input=raw, capture_output=True, timeout=120)
        if result.returncode:
            raise RuntimeError(f"{path} {index} {result.stderr.decode(errors='replace').strip()}")
        scores = list(map(float, result.stdout.split()))
        if len(scores) != len(AXES):
            raise ValueError("Etterna 8개 MSD 값 누락")
        values = dict(zip(AXES, scores))
        charts.append({**source, "title": song.title, "artist": song.artist, "chart_index": index,
                       "difficulty": chart.difficulty, "description": chart.description, "meter": chart.meter,
                       "chartkey": key, "rows": len(rows), "timed_rows_sha256": digest,
                       "timed_rows_file": str(rows_path), "quantized_beats": 0, "duration_seconds": rows[-1][0],
                       **values, "primary": max(AXES[1:], key=values.get)})
    return charts, empty


def sources(directory, manifest):
    for pack in json.loads(manifest.read_bytes())["packs"]:
        for member in pack["members"]:
            path = directory / str(pack["smo_id"]) / member["local_name"]
            yield {"pack_id": pack["smo_id"], "mirror": pack["download"], "member": member["member"],
                   "path": str(path), "sha256": member["sha256"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    origin = cli.add_mutually_exclusive_group(required=True)
    origin.add_argument("--sources-dir", type=Path, help="fetch_sources.py로 복원한 5팩 디렉터리")
    origin.add_argument("--file", action="append", type=Path, help="별도 SM/SSC 한 파일. 여러 번 지정 가능")
    cli.add_argument("--sources", type=Path, default=HERE / "sources.json")
    cli.add_argument("--runner", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True, help="원시 타건행과 측정 표를 쓸 비공개 폴더")
    cli.add_argument("--workers", type=int, default=2)
    args = cli.parse_args()
    output = args.out.resolve()
    if output.is_relative_to(HERE.parents[2]) or args.workers < 1:
        cli.error("저장소 밖의 출력 경로와 양수 workers가 필요합니다")
    if version("simfile") != "2.1.1":
        cli.error("이 측정은 simfile 2.1.1로 재현합니다")
    if args.sources_dir:
        entries = list(sources(args.sources_dir.resolve(), args.sources))
    else:
        entries = [{"pack_id": "", "mirror": "", "member": p.name, "path": str(p.resolve()),
                    "sha256": sha256(p.read_bytes())} for p in args.file]
    os.umask(0o077)
    (output / "rows").mkdir(parents=True, exist_ok=True)
    runner = args.runner.resolve()
    count = empty_count = 0
    with ProcessPoolExecutor(args.workers) as pool, \
            (output / "ratings.tsv").open("w", encoding="utf-8", newline="") as ratings_file, \
            (output / "empty.tsv").open("w", encoding="utf-8", newline="") as empty_file:
        ratings = csv.DictWriter(ratings_file, FIELDS, delimiter="\t", lineterminator="\n")
        empty = csv.DictWriter(empty_file, SOURCE_FIELDS + ["chart_index", "difficulty", "rows"],
                               delimiter="\t", lineterminator="\n")
        ratings.writeheader()
        empty.writeheader()
        for results, skipped in pool.map(calculate, ((s, output, runner) for s in entries)):
            ratings.writerows(results)
            empty.writerows(skipped)
            count += len(results)
            empty_count += len(skipped)
    manifest = {"input_files": len(entries), "chart_rows": count, "empty_charts": empty_count,
                "calculator_sha256": sha256(runner.read_bytes()), "serializer_sha256": sha256(Path(__file__).read_bytes()),
                "official_rate": "MinaSDCalc(rows,4,calc).at(3)", "simfile": version("simfile"),
                "ratings_sha256": sha256((output / "ratings.tsv").read_bytes())}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
