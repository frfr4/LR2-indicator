"""양수 BPM의 일반 SP7 차분에서 박·키 입력·BPM·STOP을 보존한 4/4 마디선 대조본을 만든다.

python -S timing_audit_control.py private/original/MD5.bms private/controls
키음과 BGA를 제외한 비공개 계산용 대조본만 작성한다. LN/지뢰/추가 채널이 있는 파일은 거부한다.
"""
import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import md5
from math import lcm
from pathlib import Path
import re

from timing_audit import raw_timing


def control(source):
    data = source.read_bytes()
    if md5(data).hexdigest() != source.stem:
        raise ValueError("원본 MD5 불일치")
    _, _, starts, lengths, _ = raw_timing(data)
    offsets = [Fraction(0)]
    for m in range(len(starts)):
        offsets.append(offsets[-1] + lengths.get(m, 1))
    headers = []
    events = defaultdict(dict)
    for line in data.decode("latin1").upper().splitlines():
        line = line.strip()
        if re.match(r"#(?:BPM(?:\w\w)?|STOP\w\w|RANK|TOTAL|PLAYER)\s", line):
            headers.append(line)
        if re.match(r"#(?:LNOBJ|LNTYPE)\s", line):
            raise ValueError("LN은 이 제어의 범위 밖")
        row = re.fullmatch(r"#(\d{3})(\w\w):\s*(\S+)", line)
        if not row:
            continue
        measure, channel, cells = row.groups()
        if channel in {"01","02","04","06","07"}:
            continue
        if channel not in {"03","08","09","11","12","13","14","15","16","18","19"} or len(cells)%2:
            raise ValueError("SP7 탭/스크래치 및 BPM·STOP 외 채널")
        measure = int(measure)
        for i in range(0, len(cells), 2):
            token = cells[i:i+2]
            if token == "00":
                continue
            pos = offsets[measure] + lengths.get(measure, 1)*Fraction(i, len(cells))
            m = int(pos)
            if m > 999 or pos-m in events[m, channel]:
                raise ValueError("대조본의 마디 범위 또는 데이터 중첩")
            events[m, channel][pos-m] = token
    result = headers[:]
    for (m, channel), row in sorted(events.items()):
        n = lcm(*(x.denominator for x in row))
        if n > 32768:
            raise ValueError("희소 제어본의 단일 마디 토큰열이 과도함")
        cells = ["00"]*n
        for frac, token in row.items():
            cells[int(frac*n)] = token
        result.append(f"#{m:03d}{channel}:{''.join(cells)}")
    return ("\n".join(result)+"\n").encode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("private_controls", type=Path)
    args = parser.parse_args()
    content = control(args.source)
    args.private_controls.mkdir(exist_ok=True, parents=True)
    output = args.private_controls / (md5(content).hexdigest()+".bms")
    if output.exists() and output.read_bytes() != content:
        raise ValueError("기존 파일 내용이 다름")
    if not output.exists():
        output.write_bytes(content)
    print(output)
