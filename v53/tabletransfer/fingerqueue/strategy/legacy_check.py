"""Replay the unchanged 186-condition PAPARAZZI benchmark through the strategy engine."""
import argparse
from contextlib import redirect_stdout
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent / "review2/anmitsu"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(chart, old_clock, engine, output):
    chart, old_clock, engine, output = (
        Path(value).resolve() for value in (chart, old_clock, engine, output))
    expected_path = LEGACY / "conditions.tsv"
    if output == expected_path.resolve():
        raise ValueError("the historical benchmark cannot be the output file")
    expected = expected_path.read_bytes()
    expected_rows = list(csv.DictReader(io.StringIO(expected.decode()), delimiter="\t"))
    if len(expected_rows) != 186:
        raise ValueError("expected the original 186-condition benchmark")

    saved_path, saved_argv = sys.path[:], sys.argv[:]
    try:
        # The original loader inserts its sibling audit/clock helpers into
        # sys.path. Restore the caller's path and argv even if replay fails.
        legacy = load_module("_strategy_legacy_anmitsu", LEGACY / "run.py")
        current = load_module("_strategy_engine_controls", HERE / "engine_controls.py")

        def replay_adapter(exe, heads, total, notes, keys, hp=80):
            rows = current.replay(
                exe,
                [(float(time), int(lane), bool(focus)) for time, lane, focus in notes],
                sorted(keys.items()),
                rank=2, heads=heads, total=total, entry=hp, gauge=1)
            return [[str(row["tick"]), str(row["lane"]), str(row["index"]),
                     str(row["grade"]), str(int(row["focus"])), format(row["hp"], ".17g")]
                    for row in rows]

        # No benchmark condition, target, timing rule or expected value changes.
        # chart_rows() inside the original main verifies the original MD5/SHA.
        legacy.replay = replay_adapter
        sys.argv = [str(LEGACY / "run.py"), str(chart), str(old_clock),
                    str(engine), str(output)]
        with redirect_stdout(io.StringIO()):
            legacy.main()
    finally:
        sys.path[:] = saved_path
        sys.argv[:] = saved_argv

    observed = output.read_bytes()
    observed_rows = list(csv.DictReader(io.StringIO(observed.decode()), delimiter="\t"))
    result = {
        "original_rows": len(expected_rows),
        "generated_rows": len(observed_rows),
        "original_sha256": hashlib.sha256(expected).hexdigest(),
        "generated_sha256": hashlib.sha256(observed).hexdigest(),
        "byte_equal": observed == expected,
        "fit_count": 0,
    }
    print(json.dumps(result, sort_keys=True))
    if not result["byte_equal"]:
        raise SystemExit(1)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chart", type=Path)
    parser.add_argument("old_clock", type=Path)
    parser.add_argument("engine", type=Path)
    parser.add_argument("output_tsv", type=Path)
    args = parser.parse_args()
    main(args.chart, args.old_clock, args.engine, args.output_tsv)
