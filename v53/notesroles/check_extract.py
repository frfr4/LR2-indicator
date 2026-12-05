"""Reproduce native clock/movement controls; all generated inputs stay private."""
import argparse
from pathlib import Path
import concurrent.futures
import hashlib
import json
import math
import subprocess
import time

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("private_output", type=Path)
ap.add_argument("extractor", type=Path)
ap.add_argument("qualia", type=Path)
ap.add_argument("native_source_decoder", type=Path)
a = ap.parse_args()
ROOT = a.private_output.resolve()
if ROOT.is_relative_to(Path(__file__).resolve().parents[2]):
    raise ValueError("Generated charts and source-clock dumps must stay outside public Git")
EXE = a.extractor.resolve()
CHARTS = ROOT / "checks/charts"
OUTPUT = ROOT / "checks"
CHARTS.mkdir(parents=True, exist_ok=True)
QUALIA = a.qualia.resolve()
SOURCE = a.native_source_decoder.resolve()


def save(text):
    data = text.encode("ascii")
    path = CHARTS / (hashlib.md5(data).hexdigest() + ".bms")
    path.write_bytes(data)
    return path


def stream(masks, variable_notation=False, rest=False):
    lines = ["#PLAYER 1", "#TITLE synthetic private role control", "#BPM 120",
             "#RANK 2", "#TOTAL 400", "#WAV01 dummy.wav"]
    bars = [1, 7] if rest else [1, 2, 3, 4]
    lengths = [2, .5, 1.5, .75]
    for j, bar in enumerate(bars):
        if variable_notation:
            ratio = lengths[j]
            lines += [f"#BPM{j + 1:02d} {120 * ratio:g}", f"#{bar:03d}02:{ratio:g}",
                      f"#{bar:03d}08:{j + 1:02d}"]
        count = 20 if rest else 32
        for key, channel in enumerate(("11", "12", "13", "14", "15", "18", "19"), 1):
            cells = ["01" if i < count and key in masks[(j * 32 + i) % len(masks)] else "00"
                     for i in range(32)]
            lines.append(f"#{bar:03d}{channel}:" + "".join(cells))
    if rest:
        lines.append("#00316:01")
    return save("\n".join(lines) + "\n")


def roles(row, omit_beats=False):
    out = {"role." + k: v for k, v in row["role"].items()
           if not (omit_beats and k.startswith("beat_gap_"))}
    for order, view in row["layouts"].items():
        out.update({order + ".role." + k: v for k, v in view["role"].items()})
        for device in ("keys", "pad"):
            out.update({order + "." + device + ".role." + k: v for k, v in view[device]["role"].items()})
    return out


def run(name, chart, rate=1, rowbags=True):
    cmd = [str(EXE), "--phrases", "--rate", str(rate)]
    if rowbags:
        cmd += ["--phrase-rows", "32"]
    cmd.append(str(chart))
    target = OUTPUT / (name + ".jsonl")
    started = time.perf_counter()
    with target.open("wb") as f:
        p = subprocess.run(cmd, stdout=f, stderr=subprocess.PIPE)
    if p.returncode:
        raise AssertionError((name, p.returncode, p.stderr.decode()))
    rows = [json.loads(x) for x in target.read_text().splitlines()]
    for row in rows:
        assert row["type"] in {"phrase", "chart"}
        assert set(row["layouts"]) == {"1234567", "7654321", "1357246", "6427531", "1324657", "7564231"}
    assert len(rows) == rows[-1]["phrase_count"] + 1
    assert rows[-1]["type"] == "chart"
    for key, value in rows[-1]["counts"].items():
        assert sum(x["counts"][key] for x in rows[:-1]) == value
    assert rows[-1]["counts"]["key_heads"] + rows[-1]["counts"]["scratch_heads"] == rows[-1]["metadata"]["decoded_heads"]
    if rowbags:
        assert all(x["counts"]["key_rows"] <= 32 for x in rows[:-1])
    return rows, time.perf_counter() - started, target.stat().st_size


def compare(a, b, factor=1, omit_beats=False):
    assert len(a) == len(b)
    worst = (0., None)
    compared = 0
    for i, (x, y) in enumerate(zip(a, b)):
        assert x["counts"] == y["counts"]
        xx, yy = roles(x, omit_beats), roles(y, omit_beats)
        assert xx.keys() == yy.keys()
        for key in xx:
            delta = abs(xx[key] - yy[key])
            if delta > worst[0]:
                worst = delta, (i, key, xx[key], yy[key])
            assert delta <= 1e-8, (i, key, xx[key], yy[key])
            compared += 1
        for key in ("time_start_s", "time_end_s"):
            assert abs(x[key] - factor * y[key]) <= 1e-8
    return {"role_values_compared": compared, "max_absolute_difference": worst}


patterns = {
    "parallel2": [[1, 3], [2, 4], [5, 7], [2, 6]],
    "js2132": [[1, 3], [2], [4, 6, 7], [1, 5]],
    "hs31": [[1, 3, 5], [2]],
}
inputs = {name: stream(masks) for name, masks in patterns.items()}
inputs["notation"] = stream(patterns["parallel2"], variable_notation=True)
inputs["rest"] = stream(patterns["parallel2"], rest=True)
inputs["chord4_after_gap"] = save("\n".join([
    "#PLAYER 1", "#TITLE synthetic chord run control", "#BPM 120", "#RANK 2", "#TOTAL 300",
    "#WAV01 dummy.wav",
    "#00111:" + "".join("01" if i == 0 else "00" for i in range(32)),
    "#00112:" + "".join("01" if 8 <= i < 12 else "00" for i in range(32)),
    "#00114:" + "".join("01" if 8 <= i < 12 else "00" for i in range(32)),
]) + "\n")
inputs["ln_stop"] = save("""#PLAYER 1
#TITLE synthetic LN STOP control
#BPM 120
#BPM01 180
#STOP01 48
#RANK 2
#TOTAL 300
#WAV01 dummy.wav
#00111:01000100
#00152:01000001
#00156:01000000
#00208:01
#00209:0001
#00211:01010101
#00256:00010000
#00311:01010101
#00316:00010001
#00411:01
""")

jobs = [("qualia05", QUALIA, .5, True), ("qualia1", QUALIA, 1, True),
        ("qualia15", QUALIA, 1.5, True), ("qualia_beats", QUALIA, 1, False)]
jobs += [(name, path, 1, name != "ln_stop") for name, path in inputs.items()]
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = dict(zip((j[0] for j in jobs), pool.map(lambda args: run(*args), jobs)))

summary = {"schema": "notesroles-extract-checks-v1", "fit_count": 0}
summary["speed"] = {
    ".5": compare(results["qualia1"][0], results["qualia05"][0], factor=.5),
    "1.5": compare(results["qualia1"][0], results["qualia15"][0], factor=1.5),
}
q = results["qualia1"][0][-1]
assert q["native"]["s"] == [694.55, 226.14, 736.53, 383.76, 129.84, 567.49, 184.5, 0]
assert q["native"]["jack_unrounded"] == 383.7611700978539
assert results["qualia05"][0][-1]["native"]["jack_unrounded"] < q["native"]["jack_unrounded"] < results["qualia15"][0][-1]["native"]["jack_unrounded"]
summary["qualia"] = {"phrases_rows32": q["phrase_count"],
                    "phrases_beats4": results["qualia_beats"][0][-1]["phrase_count"],
                    "role_leaves_per_record": len(roles(q)), "native": q["native"],
                    "seconds_parallel": {name: result[1] for name, result in results.items() if name.startswith("qualia")},
                    "row_jsonl_bytes": results["qualia1"][2]}

summary["notation"] = compare(results["parallel2"][0], results["notation"][0], omit_beats=True)
def source_times(path):
    text = subprocess.check_output([str(SOURCE), str(path)], text=True)
    return [(float(p[3]), float(p[4]), int(p[5])) for line in text.splitlines()
            if (p := line.split()) and p[0] == "N"]
assert source_times(inputs["parallel2"]) == source_times(inputs["notation"])
summary["notation"]["native_source_clock_exact_equal"] = True

summary["same_density_shapes"] = {}
for name in patterns:
    x = results[name][0][-1]
    summary["same_density_shapes"][name] = {
        "heads": x["counts"]["key_heads"], "key_rows": x["counts"]["key_rows"],
        "key_nps": x["intensity"]["key_nps"],
        "role": {key: x["role"][key] for key in (
            "js21_pair_fraction", "hs31_pair_fraction", "double_disjoint_pair_fraction",
            "width_entropy_bits", "row_gap_cv", "regular_rehit4_head_fraction")},
    }
assert {x["heads"] for x in summary["same_density_shapes"].values()} == {256}
assert {x["key_rows"] for x in summary["same_density_shapes"].values()} == {128}
assert {x["key_nps"] for x in summary["same_density_shapes"].values()} == {32}
assert summary["same_density_shapes"]["parallel2"]["role"]["double_disjoint_pair_fraction"] == 1
assert summary["same_density_shapes"]["hs31"]["role"]["hs31_pair_fraction"] == 1
assert summary["same_density_shapes"]["js2132"]["role"]["js21_pair_fraction"] > 0

rest = results["rest"][0]
assert [x["counts"]["key_rows"] for x in rest[:-1]] == [20, 20]
assert rest[0]["counts"]["scratch_heads"] == 1 and rest[1]["counts"]["scratch_heads"] == 0
summary["rest"] = {"row_counts": [20, 20], "scratch_only_assigned_to_preceding_time_interval": True}
chord = results["chord4_after_gap"][0][-1]
assert chord["counts"]["key_rows"] == 5 and chord["counts"]["key_heads"] == 9
assert chord["role"]["chord_run4_fraction"] == .2
assert chord["role"]["consecutive_rehit4_head_fraction"] == 2 / 9
summary["chord4_after_gap"] = {"four_repeated_chords_after_a_different_lead_interval": True,
                              "qualifying_terminal_onsets": 1, "qualifying_key_heads": 2}

ln = results["ln_stop"][0]
assert ln[-1]["counts"]["ln_heads"] == 2 and ln[-1]["counts"]["scratch_ln_heads"] == 1
expected = [(4, 2., 4.), (8, 4., 17 / 3), (12, 17 / 3, 7.), (16, 7., 25 / 3)]
assert len(ln) == len(expected) + 1
for row, (beat, start, end) in zip(ln, expected):
    assert row["beat_start"] == beat
    assert abs(row["time_start_s"] - start) < 1e-8
    assert abs(row["time_end_s"] - end) < 1e-8
summary["ln_stop"] = {"native_heads": ln[-1]["metadata"]["decoded_heads"], "ln_heads": 2,
                      "scratch_ln_heads": 1, "four_native_clock_windows": True,
                      "held_role_present": ln[-1]["role"]["other_ln_hold_fraction"] > 0}
assert summary["ln_stop"]["held_role_present"]
summary["all_counts_additive"] = True
summary["row_limit"] = True
summary["status"] = "PASS"
(ROOT / "extract-checks.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary, indent=2))
