"""Reuse already measured hand windows and keep the previously uncovered original-chart traces."""
import argparse
import csv
import gzip
import hashlib
import io
import subprocess
from pathlib import Path

from input_tables import HERE, R, read_rows


def run(executable, charts):
    saved = HERE.parent / "human/results"
    prior = {}
    for name in ("archived-hand-windows.tsv.gz", "extra-hand-windows.tsv.gz"):
        with gzip.open(saved / name, "rt", encoding="utf8") as stream:
            for row in csv.DictReader(stream, delimiter="\t"):
                prior.setdefault(row["md5"], []).append(row)

    file_by_hash = {}
    for row in read_rows(R / "native-cohort.tsv"):
        if row["available"] == "1":
            key = row["md5"]
            path = charts / (key + ".bms")
            if hashlib.md5(path.read_bytes()).hexdigest() != key:
                raise ValueError("unexpected source hash: " + key)
            file_by_hash[key] = path
    if not set(prior) <= file_by_hash.keys():
        raise ValueError("original fixed-hand cohort is incomplete")
    measured = subprocess.run([str(executable.resolve()), *[file_by_hash[k] for k in sorted(file_by_hash)]],
                              capture_output=True, text=True, check=True)
    table = csv.DictReader(io.StringIO(measured.stdout), delimiter="\t")
    groups = {}
    for row in table:
        groups.setdefault(row["md5"], []).append(row)
    if groups.keys() != file_by_hash.keys() or any(len(v) != 60 for v in groups.values()):
        raise ValueError("incomplete per-layout measurements")
    for key, rows in prior.items():
        if groups[key] != rows:
            raise ValueError("existing hand window differs: " + key)
    result = io.StringIO()
    writer = csv.DictWriter(result, fieldnames=table.fieldnames, delimiter="\t", lineterminator="\n")
    writer.writeheader()
    uncovered = sorted(groups.keys() - prior.keys())
    for key in uncovered:
        writer.writerows(groups[key])
    (saved / "risk-hand-windows.tsv.gz").write_bytes(gzip.compress(result.getvalue().encode(), mtime=0))
    print(f"{len(prior)} verified prior charts, {len(uncovered)} additional charts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("charts", type=Path)
    args = parser.parse_args()
    run(args.executable, args.charts)
