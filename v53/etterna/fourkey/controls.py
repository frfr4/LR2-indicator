"""두 손 타수·속도가 같은 4키 동시치기를 대조한다."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path


def calculate(runner, mode, timed_rows):
    output = subprocess.check_output([runner, mode], input=timed_rows, text=True)
    scores = list(map(float, output.split()))
    if len(scores) != 8:
        raise ValueError("MinaCalc 출력은 8열이어야 함")
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runner", type=Path)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(["cycle", "interval_ms", "rows", "taps", "Chordjack", "JackSpeed",
                     "direct_cj_js_equal", "direct_all_equal"])
    for cycle in [(5,), (5, 10), (5, 9, 10, 6), (5, 9)]:
        grips = ["".join(str(k + 1) for k in range(4) if mask & (1 << k)) for mask in cycle]
        for interval in [125, 100]:
            rows = "".join(f"{(500 + i * interval) / 1000:.3f} {cycle[i % len(cycle)]}\n"
                           for i in range(256))
            canonical = calculate(args.runner.resolve(), "--official-1x", rows)
            direct = calculate(args.runner.resolve(), "--direct", rows)
            writer.writerow([" ".join(grips), interval, 256, 512, canonical[6], canonical[5],
                             int(canonical[5:7] == direct[5:7]), int(canonical == direct)])


if __name__ == "__main__":
    main()
