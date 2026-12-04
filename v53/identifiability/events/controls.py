"""실제 6개 재배치와 합성 표기·종단·타임라인·실패 처리를 검산한다."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from extract import check, run

ORDERS = ("1234567", "7654321", "1357246", "6427531", "1324657", "7564231")
CHANNELS = b"1234589"
LANES = re.compile(rb"(?mi)^([ \t]*#\d{3}[15D])([1234589])(:)")
HEADER = b"#PLAYER 1\n#BPM 120\n#TOTAL 333\n#RANK 3\n#LNOBJ ZZ\n"


def save(directory, content):
    path = directory / (hashlib.md5(content).hexdigest() + '.bms')
    path.write_bytes(content)
    return path


def decode(exe, path):
    data = json.loads(subprocess.check_output([exe, path]))
    check(data, data['legacy'])
    return data


def remap_mask(mask, order):
    return (mask & 128) | sum(1 << i for i, char in enumerate(order)
                              if mask & (1 << (int(char) - 1)))


def layouts(exe, temp, files):
    for path in files:
        content = path.read_bytes()
        # File hashes change on remapping. The six real sources have no
        # branch selection. Reject random charts rather than comparing seeds.
        if re.search(rb'(?mi)^\s*#(?:SET)?RANDOM\b', content):
            raise ValueError('physical rewrite control requires no RANDOM branch')
        original = decode(exe, path)
        for order in ORDERS:
            def replace(m):
                source_lane = 1 + CHANNELS.index(m[2])
                physical = order.index(str(source_lane))
                return m[1] + bytes([CHANNELS[physical]]) + m[3]

            shifted = decode(exe, save(temp, LANES.sub(replace, content)))
            for field in ('gauge_heads', 'total', 'rank', 'changes', 'bpm_time', 'bpm_beat'):
                assert shifted[field] == original[field], field
            expect_notes = [[order.index(str(lane+1)) if lane < 7 else 7, *fields]
                            for lane, *fields in original['notes']]
            expect_notes.sort(key=lambda row: (row[1], row[0]))
            assert shifted['notes'] == expect_notes
            expected = [[t, *(remap_mask(mask,order) for mask in masks)]
                        for t,*masks in original['edges']]
            assert shifted['edges'] == expected
    return len(files) * len(ORDERS)


def controls(exe, maps, coverage, temp):
    files = sorted(coverage.glob('*.bms')) if coverage is not None else []
    if coverage is not None and len(files) != 6:
        raise ValueError('expected the six external sources from coverage')
    a = HEADER + b"#00151:01000100\n#00156:00010001\n#00113:010000ZZ\n#00111:00010100\n#00114:00010001\n#00216:01\n"
    original_path = save(temp,a)
    chart = decode(exe, original_path)
    obj, edges = chart['notes'], chart['edges']
    assert [0,2.,3.,4.,1] in obj and [2,2.,3.5,4.,1] in obj
    assert [7,2.5,3.5,5.,1] in obj and [7,4.,4.,8.,1] in obj
    assert [0,2.5,2.5,5.,0] in obj and [0,3.,3.,6.,0] in obj
    assert edges == [[2.,5,5,0,0,5],[2.5,136,128,0,5,133],
                     [3.,0,0,1,133,132],[3.5,8,0,132,132,0],[4.,128,0,0,0,0]]
    # Same judged duration for LNOBJ and alternating tokens on a 5x channel.
    equivalent = decode(exe, save(temp,a.replace(b'13:010000ZZ',b'53:01000001')))
    assert equivalent['notes'] == obj and equivalent['edges'] == edges
    # Move the scratch tail behind the last non-scratch tap. No changed onset.
    moved = decode(exe, save(temp,a.replace(b'56:00010001',b'56:00010000').replace(b'#00216:01',b'#00216:01\n#00256:0001')))
    assert moved['legacy'] == chart['legacy'] and moved['edges'] != edges
    assert moved['edges'][-1][1:4] == [0,0,128]
    # At beat 5 the rate doubles and movement pauses for exactly 0.25 s.
    timed = decode(exe,save(temp,a+b'#BPM01 240\n#STOP01 48\n#00108:00010000\n#00109:00010000\n'))
    assert timed['bpm_beat'][-1] == [5,240] and timed['bpm_time'][-1] == [2.5,240]
    assert [2.75,1,0.25,0] in timed['changes']
    assert [2,2.,3.25,4.,1] in timed['notes']
    empty = decode(exe,save(temp,HEADER+b'#00101:01\n'))
    assert empty['gauge_heads'] == 0 and empty['edges'] == [] and empty['legacy'] == [[],[]]
    # Invalid source and truncated LN are isolated. The valid result resumes.
    invalid = save(temp, HEADER + b'#00156:01\n')
    wrong = temp / ('0' * 32 + '.bms')
    wrong.write_bytes(a)
    report = run(exe,temp/'cache',[original_path,invalid,wrong])
    assert report['summary']['charts'] == 1 and len(report['errors']) == 2
    assert len(list((temp/'cache').rglob('*.json.gz'))) == 1
    retry = run(exe,temp/'cache',[original_path],None,True)
    assert retry['summary']['charts'] == 0 and 'no archived clock' in retry['errors'][original_path.stem]
    clocks = temp/'incorrect-clocks'
    clocks.write_text(' '.join([original_path.stem,*(['0'] * 73),'0','0'])+'\n')
    mismatch = run(exe,temp/'cache',[original_path],clocks,True)
    assert mismatch['summary']['charts'] == 0 and 'rows differ' in mismatch['errors'][original_path.stem]
    chart_again = run(exe,temp/'cache',[original_path])
    assert chart_again['charts'] == report['charts']
    return dict(synthetic_layouts=layouts(exe,temp,[original_path]),
                real_chart_layouts=layouts(exe,temp,files),**json.loads(subprocess.check_output([maps])))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('validation requires Python without -O')
    p=argparse.ArgumentParser()
    p.add_argument('exe',type=Path)
    p.add_argument('layouts',type=Path)
    p.add_argument('scratch',type=Path)
    p.add_argument('--coverage',type=Path)
    args=p.parse_args()
    with tempfile.TemporaryDirectory(dir=args.scratch) as name:
        print(json.dumps(controls(args.exe.resolve(),args.layouts.resolve(),args.coverage,Path(name)),sort_keys=True))
