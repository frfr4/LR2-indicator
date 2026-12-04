"""원생 4키 발음행의 동시치기 그립 전환을 센다. 입력 한 줄은 초와 건반 마스크."""
import argparse
import gzip
import json
import math
from pathlib import Path


def read_rows(path):
    rows = []
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    for line in raw.decode("ascii").splitlines():
        time, keys = line.split()
        time, keys = float(time), int(keys)
        if not math.isfinite(time) or not 1 <= keys <= 15:
            raise ValueError(f"{path}: 입력 시각 또는 4키 마스크 오류")
        if rows and time <= rows[-1][0]:
            raise ValueError(f"{path}: 발음행 순서 오류")
        rows.append((time, keys))
    if len(rows) < 2:
        raise ValueError(f"{path}: 두 행 이상 필요")
    return rows


def inspect(rows):
    chord_pairs = 0
    changed_shared = 0
    same_grip = 0
    disjoint = 0
    for (_, last), (_, now) in zip(rows, rows[1:]):
        if last.bit_count() < 2 or now.bit_count() < 2:
            continue
        chord_pairs += 1
        if last == now:
            same_grip += 1
        elif last & now:
            changed_shared += 1
        else:
            disjoint += 1

    linked_triples = 0
    transferred = 0
    for (_, first), (_, second), (_, third) in zip(rows, rows[1:], rows[2:]):
        if min(first.bit_count(), second.bit_count(), third.bit_count()) < 2:
            continue
        if first == second or second == third:
            continue
        if first & second and second & third:
            linked_triples += 1
            if not (first & second & third):
                transferred += 1

    # 짧은 실제 예시를 표시할 때만 빠르고 연속적인 5행을 고른다.
    # 같은 레인이 네 행 내내 남는 예시는 따로 다룰 수 있도록 여기서 거른다.
    example = None
    for i in range(len(rows) - 4):
        window = rows[i:i + 5]
        masks = [m for _, m in window]
        if any(m.bit_count() < 2 for m in masks):
            continue
        if any(a == b or not a & b for a, b in zip(masks, masks[1:])):
            continue
        if any(b[0] - a[0] > 0.250001 for a, b in zip(window, window[1:])):
            continue
        if any(a & b & c & d for a, b, c, d in zip(masks, masks[1:], masks[2:], masks[3:])):
            continue
        example = {
            "times_s": [round(t, 4) for t, _ in window],
            "lanes": ["".join(str(j + 1) for j in range(4) if m & (1 << j)) for m in masks],
        }
        break
    return dict(rows=len(rows), chord_pairs=chord_pairs, changed_shared=changed_shared,
                same_grip=same_grip, disjoint=disjoint, linked_triples=linked_triples,
                transferred=transferred, example=example)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(inspect(read_rows(parser.parse_args().rows)), ensure_ascii=False, indent=2))
