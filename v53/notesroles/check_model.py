"""Audit a frozen portable classifier on existing native physical controls.

This program never fits a model, assigns phrase targets, or changes controls to
obtain a desired prediction. Metamorphic failures are reported after all outputs
are saved. JS/HS versus single-row trends are observations, not asserted labels.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from fractions import Fraction
import gzip
import hashlib
import importlib.util
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RATES = (.5, 1., 1.5)
PHRASE_ARGS = ["--phrases", "--phrase-rows", "32"]
PATTERNS = {
    "jumpstream_2_1", "handstream_3_1", "single_js_order", "single_hs_order",
    "paired_two_note_roll", "cyclic_two_note_roll", "wide_chords_2_3", "single_jack",
    "fixed_pair_chordjack", "short_rehit_handoff", "paired_offset_singles",
    "js_split_near", "js_split_offset", "hs_split_near", "hs_split_offset",
    "hs_then_blank", "hs_then_singles", "hs_then_delay", "hs_then_jack", "js_plus_scratch",
}
SEMANTIC_PROBES = {"jumpstream_2_1", "handstream_3_1", "single_js_order", "single_hs_order"}
POOL_STATS = {"mean", "heads_mean", "std", "q50", "q90", "max", "successive_change"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest_value(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def helpers():
    """Load the current project functions without changing the caller's path."""
    saved_path = sys.path[:]
    sentinel = object()
    names = ("split", "_notesroles_check_features", "_notesroles_check_train")
    saved_modules = {name: sys.modules.get(name, sentinel) for name in names}
    try:
        sys.path.insert(0, str(HERE))
        loaded = {}
        for name, filename in zip(names, ("split.py", "features.py", "train.py")):
            spec = importlib.util.spec_from_file_location(name, HERE / filename)
            if spec is None or spec.loader is None:
                raise ValueError("Cannot load project helper " + filename)
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            loaded[filename] = module
        if loaded["features.py"].PHRASE_ARGS != PHRASE_ARGS:
            raise ValueError("Training and control phrase arguments differ")
        return loaded["features.py"], loaded["train.py"].predict_export
    finally:
        sys.path[:] = saved_path
        for name, previous in saved_modules.items():
            if previous is sentinel:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


def difference(a, b, atol):
    if set(a) != set(b):
        return dict(schema_equal=False, compared=0, changed=[], changed_count=None,
                    missing_before=sorted(set(b) - set(a)), missing_after=sorted(set(a) - set(b)),
                    max_abs_difference=None, equal=False)
    changed = []
    high = 0.
    for name in sorted(a):
        left, right = float(a[name]), float(b[name])
        if not math.isfinite(left) or not math.isfinite(right):
            raise ValueError("Non-finite audit input: " + name)
        delta = abs(right - left)
        high = max(high, delta)
        if delta > atol:
            changed.append(dict(feature=name, before=left, after=right, delta=right - left))
    return dict(schema_equal=True, compared=len(a), changed=changed, changed_count=len(changed),
                max_abs_difference=high, equal=not changed)


def public_diff(d):
    return {k: v for k, v in d.items() if k != "changed"} | {
        "changed_features": [r["feature"] for r in d.get("changed", [])]
    }


def raw_roles(row, flatten):
    result = {"motion." + k: v for k, v in flatten(row["role"]).items()}
    for order, layout in sorted(row["layouts"].items()):
        result.update({order + ".geometry." + k: v for k, v in flatten(layout["role"]).items()})
        for device in ("keys", "pad"):
            result.update({order + "." + device + "." + k: v
                           for k, v in flatten(layout[device]["role"]).items()})
    return result


def native_hand_intensity(row, flatten):
    result = {}
    for order, layout in sorted(row["layouts"].items()):
        for device in ("keys", "pad"):
            result.update({order + "." + device + "." + k: v
                           for k, v in flatten(layout[device]["intensity"]).items()})
    return result


def selected_role_sources(model_features, available):
    names, unrelated = set(), []
    for feature in model_features:
        if feature.startswith("global."):
            candidate = feature.removeprefix("global.")
        elif feature.startswith("local.") and feature.rsplit(".", 1)[1] in POOL_STATS:
            candidate = feature.removeprefix("local.").rsplit(".", 1)[0]
        else:
            unrelated.append(feature)
            continue
        if candidate not in available:
            raise ValueError("Cannot map a model feature to its phrase role source: " + feature)
        names.add(candidate)
    return sorted(names), unrelated


def select_controls(path):
    manifest = json.loads(path.read_text())
    selected = [r for r in manifest["charts"] if float(r["bpm"]) == 133 and r["order"] == "1234567"]
    if len(selected) != 20 or {r["pattern"] for r in selected} != PATTERNS:
        raise ValueError("Expected the existing 20 controls at BPM 133, order 1234567")
    output = {}
    for row in selected:
        source = Path(row["path"])
        if not source.is_absolute():
            source = path.parent / source
        source = source.resolve()
        raw = source.read_bytes()
        if hashlib.md5(raw).hexdigest() != row["md5"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
            raise ValueError("Control source checksum changed: " + row["pattern"])
        output[row["pattern"]] = row | {"resolved_path": source}
    return manifest, output


def extract(control, rate, exe, output, binary_hash, feature_module, model_features):
    recipe = dict(arguments=PHRASE_ARGS, rate=rate, extractor_sha256=binary_hash)
    cache = output / "native" / digest_value(recipe) / (control["md5"] + ".jsonl.gz")
    receipt = cache.with_suffix(cache.suffix + ".receipt.json")
    cached = cache.exists() and receipt.exists()
    if cached:
        proof = json.loads(receipt.read_text())
        if (proof.get("source_sha256") != control["sha256"] or proof.get("recipe") != recipe
                or proof.get("cache_sha256") != sha(cache)):
            raise ValueError("Native control cache provenance changed")
        raw = gzip.decompress(cache.read_bytes())
    else:
        p = subprocess.run([str(exe), *PHRASE_ARGS, "--rate", str(rate), str(control["resolved_path"])],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
        if p.returncode:
            raise ValueError("Native control extraction failed for " + control["pattern"] +
                             ": " + p.stderr.decode(errors="replace")[:1000])
        raw = p.stdout
        cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = cache.with_suffix(cache.suffix + ".tmp")
        tmp.write_bytes(gzip.compress(raw, mtime=0))
        tmp.replace(cache)
        write_json(receipt, dict(source_sha256=control["sha256"], recipe=recipe, cache_sha256=sha(cache)))
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    charts = [r for r in records if r["type"] == "chart"]
    phrases = [r for r in records if r["type"] == "phrase"]
    if len(charts) != 1 or not phrases:
        raise ValueError("Missing chart/phrase native records")
    chart = charts[0]
    if chart["id"] != control["md5"] or chart["rate"] != rate or chart["window_mode"] != "key_rows" or chart["phrase_rows"] != 32:
        raise ValueError("Cached native condition differs from the requested one")
    if len(phrases) != chart["phrase_count"]:
        raise ValueError("Incomplete phrase cache")
    for name, value in chart["counts"].items():
        if sum(r["counts"][name] for r in phrases) != value:
            raise ValueError("Native phrase counts do not sum to chart counts")
    vector = feature_module.pool(records)
    missing = sorted(set(model_features) - set(vector))
    if missing:
        raise ValueError("Model feature missing from native pool: " + repr(missing[:5]))
    chosen = {name: vector[name] for name in model_features}
    if not all(math.isfinite(float(v)) for v in chosen.values()):
        raise ValueError("Non-finite selected model feature")
    native = chart["native"]
    if "jack_unrounded" not in native:
        raise ValueError("Extractor must expose the unchanged S JACK before final rounding")
    return dict(pattern=control["pattern"], rate=rate, records=records, chart=chart, phrases=phrases,
                vector=vector, selected=chosen, cached=cached, raw_cache=str(cache),
                raw_cache_sha256=sha(cache), selected_sha256=digest_value(chosen))


def suffix_check(before, after, body_end, model_features, feature_module, atol):
    """Compare the unchanged HS prefix; whole-chart prediction may differ."""
    def prefix(result):
        return [r for r in result["phrases"] if r["beat_start"] < body_end - 1e-8]
    a, b = prefix(before), prefix(after)
    evidence, max_raw, max_selected, max_hand = [], 0., 0., 0.
    changed_raw, changed_selected, changed_hand = set(), set(), set()
    changed_intensity = set()
    schema_equal = len(a) == len(b)
    aligned = schema_equal
    selected_sources = []
    unrelated = []
    if a:
        selected_sources, unrelated = selected_role_sources(model_features, feature_module.role_vector(a[0]))
    for index, (left, right) in enumerate(zip(a, b)):
        left_counts = {k: v for k, v in left["counts"].items()}
        right_counts = {k: v for k, v in right["counts"].items()}
        matching = (left["phrase_index"] == right["phrase_index"] and left_counts == right_counts and
                    abs(left["beat_start"] - right["beat_start"]) <= 1e-8)
        aligned &= matching
        lv, rv = feature_module.role_vector(left), feature_module.role_vector(right)
        raw = difference(raw_roles(left, feature_module.flatten), raw_roles(right, feature_module.flatten), atol)
        selected = difference({k: lv[k] for k in selected_sources}, {k: rv[k] for k in selected_sources}, atol)
        hand = difference(native_hand_intensity(left, feature_module.flatten), native_hand_intensity(right, feature_module.flatten), atol)
        intensity = difference(feature_module.flatten(left["intensity"]), feature_module.flatten(right["intensity"]), atol)
        schema_equal &= raw["schema_equal"] and selected["schema_equal"] and hand["schema_equal"]
        max_raw = max(max_raw, raw["max_abs_difference"] or 0.)
        max_selected = max(max_selected, selected["max_abs_difference"] or 0.)
        max_hand = max(max_hand, hand["max_abs_difference"] or 0.)
        changed_raw.update(x["feature"] for x in raw["changed"])
        changed_selected.update(x["feature"] for x in selected["changed"])
        changed_hand.update(x["feature"] for x in hand["changed"])
        changed_intensity.update(x["feature"] for x in intensity["changed"])
        evidence.append(dict(phrase_index=left["phrase_index"], alignment=matching,
                             before_time=[left["time_start_s"], left["time_end_s"]],
                             after_time=[right["time_start_s"], right["time_end_s"]],
                             model_role=selected, raw_role=raw, native_hand_intensity=hand,
                             exposure_intensity=intensity))
    result = dict(before=before["pattern"], after=after["pattern"], rate=before["rate"],
                  prefix_bags_before=len(a), prefix_bags_after=len(b), aligned=bool(aligned),
                  prefix_key_heads_before=sum(r["counts"]["key_heads"] for r in a),
                  prefix_key_heads_after=sum(r["counts"]["key_heads"] for r in b),
                  pool_eligible_prefix_bags=sum(r["counts"]["key_heads"] >= 8 and r["counts"]["key_rows"] >= 4 for r in a),
                  selected_role_source_count=len(selected_sources), model_nonrole_features=unrelated,
                  raw_role_changed_features=sorted(changed_raw), raw_role_max_abs_difference=max_raw,
                  selected_role_changed_features=sorted(changed_selected), selected_role_max_abs_difference=max_selected,
                  native_hand_changed_features=sorted(changed_hand), native_hand_max_abs_difference=max_hand,
                  window_exposure_changed_features=sorted(changed_intensity),
                  unchanged_local_role=bool(schema_equal and aligned and not changed_raw and not changed_selected),
                  unchanged_native_hand=bool(schema_equal and aligned and not changed_hand),
                  whole_chart_prediction_before=before["prediction"], whole_chart_prediction_after=after["prediction"],
                  whole_chart_equality_required=False,
                  boundary_note="The final incomplete prefix bag may cover a different following rest. Its duration-based density is reported separately; no timestamp is changed.")
    return result, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("extractor", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("controls", type=Path)
    parser.add_argument("--public-summary", type=Path)
    parser.add_argument("--public-table", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--input-atol", type=float, default=1e-8)
    parser.add_argument("--prediction-atol", type=float, default=1e-10)
    args = parser.parse_args()
    if args.jobs < 1 or not all(math.isfinite(v) and v >= 0 for v in (args.input_atol, args.prediction_atol)):
        raise ValueError("Positive jobs and finite nonnegative tolerances required")
    out = args.private_output.resolve()
    if out.is_relative_to(ROOT):
        raise ValueError("Native phrase evidence must remain outside the public repository")
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    model_path, exe, controls_path = args.model.resolve(), args.extractor.resolve(), args.controls.resolve()
    watched = {"model": model_path, "extractor": exe, "controls": controls_path,
               "checker": Path(__file__).resolve(), "features_code": HERE / "features.py",
               "train_code": HERE / "train.py", "split_code": HERE / "split.py"}
    for destination in (args.public_summary, args.public_table):
        if destination and destination.resolve() in set(watched.values()):
            raise ValueError("Public aggregate output would replace a frozen input")
    hashes = {key: sha(path) for key, path in watched.items()}
    model = json.loads(model_path.read_text())
    if model.get("schema") != "notesroles-classifier-v1" or model.get("kind") not in {"logistic", "tree", "hist"}:
        raise ValueError("Expected a frozen notesroles portable classifier")
    names = model["features"]
    if not names or len(set(names)) != len(names) or not all(isinstance(n, str) for n in names):
        raise ValueError("Invalid portable feature list")
    feature_module, predict_export = helpers()
    manifest, controls = select_controls(controls_path)
    started = time.monotonic()
    measurements = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = {pool.submit(extract, row, rate, exe, out, hashes["extractor"], feature_module, names):
                   (pattern, rate) for pattern, row in controls.items() for rate in RATES}
        for future in as_completed(futures):
            key = futures[future]
            measurements[key] = future.result()
    ordered = sorted(measurements)
    predictions = predict_export(model, [measurements[key]["vector"] for key in ordered])
    for key, probability in zip(ordered, predictions):
        probability = float(probability)
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("Invalid portable classifier probability")
        measurements[key]["prediction"] = probability
    speed, jack, scratch, suffix, details = [], [], [], [], {}
    for pattern in sorted(PATTERNS):
        base = measurements[pattern, 1.]
        for rate in (.5, 1.5):
            altered = measurements[pattern, rate]
            delta = difference(base["selected"], altered["selected"], args.input_atol)
            pd = altered["prediction"] - base["prediction"]
            speed.append(dict(pattern=pattern, rate=rate, inputs=public_diff(delta),
                              probability_before=base["prediction"], probability_after=altered["prediction"],
                              prediction_delta=pd, prediction_invariant=abs(pd) <= args.prediction_atol,
                              invariant=delta["equal"] and abs(pd) <= args.prediction_atol))
            details[f"speed:{pattern}:{rate}"] = delta
        values = [measurements[pattern, r]["chart"]["native"]["jack_unrounded"] for r in RATES]
        edges = [values[i + 1] - values[i] for i in range(2)]
        jack.append(dict(pattern=pattern, rates=RATES, raw_jack=values, adjacent_deltas=edges,
                         monotonic=all(d >= -args.input_atol for d in edges)))
    trends = []
    for original, singles in (("jumpstream_2_1", "single_js_order"), ("handstream_3_1", "single_hs_order")):
        for rate in RATES:
            left, right = measurements[original, rate], measurements[singles, rate]
            delta = left["prediction"] - right["prediction"]
            trends.append(dict(original=original, single_order=singles, rate=rate,
                               original_probability=left["prediction"], singles_probability=right["prediction"],
                               original_minus_singles=delta,
                               observed_direction="equal_within_tolerance" if abs(delta) <= args.prediction_atol else
                                                  "original_higher" if delta > 0 else "singles_higher",
                               expected_direction_asserted=False))
    for rate in RATES:
        before, after = measurements["jumpstream_2_1", rate], measurements["js_plus_scratch", rate]
        chosen = difference(before["selected"], after["selected"], args.input_atol)
        all_features = difference(before["vector"], after["vector"], args.input_atol)
        delta = after["prediction"] - before["prediction"]
        scratch.append(dict(rate=rate, inputs=public_diff(chosen),
                            all_pooled_feature_changes=public_diff(all_features),
                            probability_before=before["prediction"], probability_after=after["prediction"],
                            prediction_delta=delta, prediction_invariant=abs(delta) <= args.prediction_atol,
                            invariant=chosen["equal"] and abs(delta) <= args.prediction_atol))
        details[f"scratch:{rate}"] = dict(selected=chosen, all_pooled_features=all_features)
        body_end = float(Fraction(controls["hs_then_blank"]["body_beats"][1]))
        for name in ("hs_then_singles", "hs_then_delay", "hs_then_jack"):
            result, evidence = suffix_check(measurements["hs_then_blank", rate], measurements[name, rate],
                                            body_end, names, feature_module, args.input_atol)
            suffix.append(result)
            details[f"suffix:{name}:{rate}"] = evidence
    condition_rows = []
    for pattern, rate in ordered:
        item = measurements[pattern, rate]
        chart, source = item["chart"], controls[pattern]
        row = dict(pattern=pattern, role="paired_semantic_probe" if pattern in SEMANTIC_PROBES else "mechanism_or_context_diagnostic",
                   source_md5=source["md5"], source_sha256=source["sha256"], bpm=133, rate=rate,
                   order="1234567", key_heads=chart["counts"]["key_heads"], scratch_heads=chart["counts"]["scratch_heads"],
                   phrase_count=chart["phrase_count"], probability_notes_source=item["prediction"],
                   raw_jack=chart["native"]["jack_unrounded"], raw_notes=chart["native"]["rawNoteScore"],
                   selected_input_sha256=item["selected_sha256"], raw_cache_sha256=item["raw_cache_sha256"])
        for axis, value in zip(chart["native"]["axes"], chart["native"]["s"]):
            row["S_" + axis] = value
        condition_rows.append(row)
    invariant_ok = (all(x["invariant"] for x in speed) and all(x["monotonic"] for x in jack)
                    and all(x["invariant"] for x in scratch)
                    and all(x["unchanged_local_role"] and x["unchanged_native_hand"] for x in suffix))
    final_hashes = {key: sha(path) for key, path in watched.items()}
    if hashes != final_hashes:
        raise ValueError("Frozen audit input/helper changed during execution")
    summary = dict(schema="notesroles-model-controls-v1", status="PASS" if invariant_ok else "CHECK_FAILED",
                   model_kind=model["kind"], probability_semantics=model.get("semantics", ""),
                   provenance=hashes, model_feature_count=len(names), selected_features=names,
                   selected_density_features=[n for n in names if n.startswith("density.")],
                   selected_beat_features=[n for n in names if ".beat_gap_" in n],
                   selected_scratch_features=[n for n in names if ".scratch_" in n],
                   source_bpm=133, source_order="1234567", rates=RATES,
                   controls_schema=manifest.get("schema"), controls_generator_sha256=manifest.get("generator_sha256"),
                   patterns=20, native_conditions=60, new_native_calls=sum(not x["cached"] for x in measurements.values()),
                   native_cache_hits=sum(x["cached"] for x in measurements.values()),
                   phrase_arguments=PHRASE_ARGS, input_atol=args.input_atol, prediction_atol=args.prediction_atol,
                   fit_count=0, synthetic_accuracy_computed=False, actual_player_accuracy_claim=False,
                   semantic_trends=trends, mechanism_diagnostics_counted_as_correct=0,
                   speed_invariance=speed, original_s_jack=jack, scratch_invariance=scratch,
                   unchanged_hs_prefix=suffix, conditions=condition_rows,
                   elapsed_s=time.monotonic() - started)
    write_json(out / "private-evidence.json", dict(provenance=hashes, comparisons=details,
               native_cache={f"{p}:{r}": measurements[p, r]["raw_cache"] for p, r in ordered}))
    write_json(out / "summary.json", summary)
    text = io.StringIO()
    writer = csv.DictWriter(text, fieldnames=list(condition_rows[0]), delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(condition_rows)
    (out / "conditions.tsv").write_text(text.getvalue(), encoding="utf-8")
    if args.public_summary:
        write_json(args.public_summary, summary)
    if args.public_table:
        args.public_table.parent.mkdir(parents=True, exist_ok=True)
        args.public_table.write_text(text.getvalue(), encoding="utf-8")
    print(json.dumps(dict(status=summary["status"], patterns=20, native_conditions=60,
                          speed_failed=sum(not x["invariant"] for x in speed),
                          jack_failed=sum(not x["monotonic"] for x in jack),
                          scratch_failed=sum(not x["invariant"] for x in scratch),
                          prefix_failed=sum(not (x["unchanged_local_role"] and x["unchanged_native_hand"]) for x in suffix),
                          fit_count=0, synthetic_accuracy_computed=False)))
    return 0 if invariant_ok else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2)
