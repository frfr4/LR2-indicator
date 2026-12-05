"""Check display-only NOTES inputs with original-clock synthetic and real charts.

Synthetic source BMS files and decoded originals stay outside the repository.
The public result contains hashes, aggregated changes, and native scores only.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(args):
    private = args.private.resolve()
    if private.is_relative_to(REPO):
        raise ValueError("Original-clock synthetic files must stay outside the repository")
    controls = module("notes_controls", REPO / "v53/notesseparation/controls.py")
    singles = module("notes_singles", REPO / "v53/notesseparation/single_audit.py")
    manifest = json.loads(args.manifest.read_text())
    entries = [dict(row, path=str(args.manifest.parent / row["path"]), cohort="synthetic")
               for row in manifest["charts"]]
    charts = private / "extra"
    charts.mkdir(parents=True, exist_ok=True)
    for name, count, seed, regular in singles.DEFAULTS:
        raw = singles.encode_bms(name, singles.lane_sequence(count, seed, regular), 150)
        md5 = hashlib.md5(raw).hexdigest()
        path = charts / (md5 + ".bms")
        path.write_bytes(raw)
        entries.append(dict(case=name, pattern=name, order="1234567", bpm=150,
                            path=str(path), cohort="single_ab", md5=md5))
    for bpm in manifest["bpms"]:
        for order in manifest["orders"]:
            body = [(beat + 28, mask) for beat, mask in controls.sequence(controls.HS, 32)]
            flat = tuple(key for mask in controls.HS for key in controls.bits(mask))
            for kind in ("blank", "singles", "jack", "delay"):
                prefix = []
                if kind != "blank":
                    for i in range(384):
                        beat = Fraction(4) + Fraction(i, 32)
                        if kind == "delay":
                            beat = Fraction(4) + Fraction(i // 2, 16) + (Fraction(1, 192) if i % 2 else 0)
                        prefix.append((beat, 1 if kind == "jack" else flat[i % len(flat)]))
                events = [(Fraction(0), 64), *prefix, *body, (Fraction(60), 64)]
                moved = controls.rows([(t, controls.remap(mask, order)) for t, mask in events])
                name = "prefix_" + kind
                raw = controls.bms(moved, bpm, f"NOTES prefix control {kind} {order}")
                md5 = hashlib.md5(raw).hexdigest()
                path = charts / (md5 + ".bms")
                path.write_bytes(raw)
                entries.append(dict(case=f"{name}_{bpm}_{order}", pattern=name, order=order,
                                    bpm=bpm, path=str(path), cohort="prefix", md5=md5))
    if args.originals:
        for path in sorted(args.originals.glob("*.bms")):
            entries.append(dict(case=path.stem, pattern=path.stem, order="1234567", bpm=None,
                                path=str(path), cohort="original", md5=hashlib.md5(path.read_bytes()).hexdigest()))

    def measure(entry):
        raw = subprocess.check_output([str(args.probe.resolve()), entry["path"]], text=True)
        value = json.loads(raw)
        if value["id"] != Path(entry["path"]).stem:
            raise ValueError("native identity mismatch")
        return {key: val for key, val in entry.items() if key != "path"} | dict(
            sha256=digest(Path(entry["path"])), **value)

    measured = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for i, result in enumerate(pool.map(measure, entries), 1):
            measured.append(result)
            if i % 60 == 0:
                print(f"NOTES native controls {i}/{len(entries)}", flush=True)
    lookup = {(row["pattern"], row["bpm"], row["order"]): row for row in measured}
    comparisons = {"suffix": [], "prefix": [], "scratch": []}
    for bpm in manifest["bpms"]:
        for order in manifest["orders"]:
            for kind in ("singles", "jack", "delay"):
                for name, blank, extra in (
                    ("suffix", "hs_then_blank", "hs_then_" + kind),
                    ("prefix", "prefix_blank", "prefix_" + kind),
                ):
                    a, b = lookup[blank, bpm, order], lookup[extra, bpm, order]
                    comparisons[name].append(dict(bpm=bpm, order=order, kind=kind,
                        **{model: b[model][0] - a[model][0] for model in ("s", "assist", "event_candidate")}))
            a, b = lookup["jumpstream_2_1", bpm, order], lookup["js_plus_scratch", bpm, order]
            comparisons["scratch"].append(dict(bpm=bpm, order=order,
                **{model: b[model][0] - a[model][0] for model in ("s", "assist", "event_candidate")}))
    positive = [row for row in measured if row["pattern"] in
                ("jumpstream_2_1", "handstream_3_1", "wide_chords_2_3")]
    summary = dict(schema="openlr2-v54-notes-event-attribution-check-1", count=len(measured), new_fits=0,
        cohorts={name: sum(row["cohort"] == name for row in measured)
                 for name in ("synthetic", "single_ab", "prefix", "original")},
        other_axes_max_change={model: max(abs(row[model][i] - row["s"][i])
            for row in measured for i in range(1, 8)) for model in ("assist", "event_candidate")},
        original_gauge_max_change=max(abs(row[key] - row[key + "_after"])
            for row in measured for key in ("easy", "hard")),
        positive={model: dict(count=len(positive), zero=sum(row[model][0] == 0 for row in positive),
            minimum=min(row[model][0] for row in positive)) for model in ("s", "assist", "event_candidate")},
        unrelated={name: {model: dict(comparisons=len(rows), changed=sum(abs(row[model]) > 1e-9 for row in rows),
            maximum_absolute_change=max(abs(row[model]) for row in rows))
            for model in ("s", "assist", "event_candidate")} for name, rows in comparisons.items()},
        single_ab=[row for row in measured if row["cohort"] == "single_ab"],
        originals=[row for row in measured if row["cohort"] == "original"],
        source_sha256={p.name: digest(p) for p in (HERE / "notes_display.hpp", HERE / "event_candidate.hpp", HERE / "event_probe.cpp", Path(__file__))},
        executable_sha256=digest(args.probe),
        interpretation="A/B correction and event attribution are evaluated separately; synthetic repetitions are not training fits or independent human ratings.")
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "verification.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    (args.output / "comparison.json").write_text(json.dumps(comparisons, indent=2) + "\n")
    with (args.output / "conditions.jsonl").open("w") as stream:
        for row in measured:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("originals", "single_ab")}, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("probe", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--originals", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    main(parser.parse_args())
