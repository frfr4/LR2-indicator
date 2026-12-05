"""Confirm the final NOTES production helper reproduces the frozen candidate.

event_probe.cpp asserts bit-exact Reading/peak/work equality before emitting
each row. This runner also compares every emitted native field to the frozen
450-condition candidate result, checking input hashes before execution.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(args):
    expected = [json.loads(row) for row in args.conditions.read_text().splitlines()]

    def verify(row):
        candidates = [root / (row["id"] + ".bms") for root in args.inputs]
        paths = [path for path in candidates if path.exists() and digest(path) == row["sha256"]]
        if not paths:
            raise ValueError("exact chart unavailable: " + row["id"])
        actual = json.loads(subprocess.check_output([str(args.probe.resolve()), str(paths[0])], text=True))
        for key, value in actual.items():
            if key not in row or row[key] != value:
                raise ValueError("candidate/product mismatch: " + row["id"] + "/" + key)
        return row["cohort"]

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        cohorts = list(pool.map(verify, expected))
    result = dict(schema="openlr2-v54-notes-production-parity-1", conditions=len(expected),
        cohorts={name: cohorts.count(name) for name in sorted(set(cohorts))},
        reading_peak_work_bit_exact=True, emitted_native_fields_exact=True, new_fits=0,
        conditions_sha256=digest(args.conditions), binary_sha256=digest(args.probe),
        source_sha256={name: digest(HERE / name) for name in
            ("notes_display.hpp", "event_candidate.hpp", "event_probe.cpp", "verify_production.py")})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("conditions", type=Path)
    parser.add_argument("probe", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=3)
    main(parser.parse_args())
