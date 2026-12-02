"""Replay the synthetic hand controls through the game's ordinary analysis and SQLite entry point."""
import argparse
import csv
import hashlib
import subprocess
import tempfile
from pathlib import Path

from controls_fixture import fixture
from input_tables import write_rows
from cohort import AXES, PRIMARY


def run(executable, out):
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        cache = root / "cache"
        cache.mkdir()
        by_hash = {}
        for name, data in fixture().items():
            digest = hashlib.md5(data).hexdigest()
            path = root / (digest + ".bms")
            path.write_bytes(data)
            by_hash[digest] = name
        table = root / "scores.tsv"
        subprocess.run([str(executable.resolve()), str(cache), str(table), *sorted(root.glob("*.bms"))], check=True)
        with table.open() as stream:
            scores = {by_hash[row[0]]: [float(v) for v in row[1:9]] for row in csv.reader(stream, delimiter="\t")}
    assert set(scores) == set(by_hash.values())
    write_rows(out / "game-controls.tsv", ["case", *AXES], ([name, *v] for name, v in sorted(scores.items())))

    def dominant(name):
        return AXES[max(PRIMARY, key=lambda i: scores[name][i])]

    expected = {"stream": "NOTES", "jack": "JACK", "fixed": "JACK", "changing": "CHORD",
                "stagger": "DELAY", "scratch": "SCRATCH", "low_total": "NOTES", "high_total": "NOTES"}
    assert {case: dominant(case) for case in expected} == expected
    assert scores["fast_jack"][AXES.index("JACK")] > scores["jack"][AXES.index("JACK")]
    assert scores["mirror"] == scores["one_hand"]
    # Keep the absolute one-hand vs alternating result in the table even if the expected
    # direction is missed. It is a separate test of the peak scale, not a class label.


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.executable, args.out)
