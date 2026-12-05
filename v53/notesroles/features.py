"""Native chart bags and local-motion distributions; no copied phrase labels."""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
PHRASE_ARGS = ["--phrases", "--phrase-rows", "32"]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def flatten(obj, prefix=""):
    out = {}
    for key, value in sorted(obj.items()):
        name = prefix + str(key)
        if isinstance(value, dict):
            out.update(flatten(value, name + "."))
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            out[name] = float(value)
    return out


def role_vector(row, order=None, device=None):
    """Identity uses dimensionless movements, with geometry kept separately."""
    import numpy as np
    out = {"motion." + k: v for k, v in flatten(row["role"]).items()}
    orders = [order] if order else sorted(row.get("layouts", {}))
    geometry = []
    for which in orders:
        layout = row["layouts"][which]
        item = {"hand." + k: v for k, v in flatten(layout.get("role", {})).items()}
        for dev in ([device] if device else ["keys", "pad"]):
            item.update({f"{dev}." + k: v for k, v in flatten(layout.get(dev, {}).get("role", {})).items()})
        geometry.append(item)
    if geometry:
        keys = sorted(geometry[0])
        assert all(sorted(g) == keys for g in geometry)
        matrix = np.array([[g[k] for k in keys] for g in geometry])
        for i, name in enumerate(keys):
            out[name + ".layout_mean"] = float(np.mean(matrix[:, i]))
            out[name + ".layout_std"] = float(np.std(matrix[:, i]))
    return out


def pool(records, order=None, device=None):
    import numpy as np
    charts = [r for r in records if r["type"] == "chart"]
    if len(charts) != 1:
        raise ValueError("One chart summary required")
    chart = charts[0]
    # Very sparse rests stay in the raw private cache, but do not form a motif.
    phrases = [r for r in records if r["type"] == "phrase" and r["counts"]["key_heads"] >= 8 and r["counts"]["key_rows"] >= 4]
    whole = role_vector(chart, order, device)
    x = {"global." + k: v for k, v in whole.items()}
    x.update({"density." + k: v for k, v in flatten(chart.get("intensity", {})).items()})
    if not phrases:
        phrases = [chart]
    vectors = [role_vector(r, order, device) for r in phrases]
    names = sorted(whole)
    if any(sorted(v) != names for v in vectors):
        raise ValueError("Native role schema changes between chart and phrase")
    arr = np.array([[v[k] for k in names] for v in vectors], dtype=float)
    weights = np.array([r["counts"]["key_heads"] for r in phrases], dtype=float)
    weights /= weights.sum()
    for j, name in enumerate(names):
        col = arr[:, j]
        values = {"mean": np.mean(col), "heads_mean": weights @ col,
                  "std": np.std(col), "q50": np.quantile(col, .5),
                  "q90": np.quantile(col, .9), "max": np.max(col),
                  "successive_change": np.mean(np.abs(np.diff(col))) if len(col) > 1 else 0.}
        for stat, value in values.items():
            x[f"local.{name}.{stat}"] = float(value)
    # Actual local speed is only for a density-only baseline and matched audits.
    for field in ("key_nps", "row_hz"):
        col = np.array([r["intensity"].get(field, 0.) for r in phrases])
        x[f"density.local_{field}_q90"] = float(np.quantile(col, .9))
        x[f"density.local_{field}_max"] = float(np.max(col))
    if not all(np.isfinite(v) for v in x.values()):
        raise ValueError("Non-finite native feature")
    return x


def extract_one(chart, manifest_dir, exe, cache, binary_hash):
    md5 = chart["md5"]
    path = Path(chart["path"])
    if not path.is_absolute():
        path = manifest_dir / path
    raw = path.read_bytes()
    if hashlib.md5(raw).hexdigest() != md5 or hashlib.sha256(raw).hexdigest() != chart["sha256"]:
        raise ValueError("Original bytes changed: " + md5)
    recipe = hashlib.sha256(json.dumps(PHRASE_ARGS).encode()).hexdigest()[:12]
    dst = cache / (binary_hash + "-" + recipe) / (md5 + ".jsonl.gz")
    if dst.exists():
        output = gzip.decompress(dst.read_bytes())
        cached = True
    else:
        process = subprocess.run([str(exe), *PHRASE_ARGS, str(path)], stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, check=True, timeout=180)
        output = process.stdout
        dst.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        dst.write_bytes(gzip.compress(output, mtime=0))
        cached = False
    records = [json.loads(line) for line in output.splitlines() if line.strip()]
    vector = pool(records)
    return dict(md5=md5, vector=vector, cache_sha256=sha(dst), native_rows=len(records), cached=cached)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("extractor", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--summary", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if a.out.resolve().is_relative_to(ROOT):
        raise ValueError("Native phrase observations must remain outside public Git")
    import numpy as np
    manifest = json.loads(a.manifest.read_text())
    charts = manifest["charts"]
    binary_hash = sha(a.extractor)
    start = time.monotonic()
    values = {}
    a.out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.jobs) as pool_exec:
        futures = {pool_exec.submit(extract_one, r, a.manifest.parent, a.extractor.resolve(), a.out / "native", binary_hash): r["md5"] for r in charts}
        for future in as_completed(futures):
            result = future.result()
            values[result["md5"]] = result
            if len(values) % 50 == 0 or len(values) == len(charts):
                print(json.dumps(dict(extracted=len(values), total=len(charts), elapsed_s=round(time.monotonic() - start, 2))), flush=True)
    ids = sorted(values)
    names = sorted(values[ids[0]]["vector"])
    if any(sorted(values[k]["vector"]) != names for k in ids):
        raise ValueError("Feature names differ across original charts")
    array = np.array([[values[k]["vector"][name] for name in names] for k in ids])
    np.savez_compressed(a.out / "features.npz", ids=np.array(ids), names=np.array(names), x=array)
    provenance = dict(schema="notesroles-features-v1", charts=len(ids), features=len(names),
                      native_rows=sum(v["native_rows"] for v in values.values()),
                      manifest_sha256=sha(a.manifest), extractor_sha256=binary_hash,
                      feature_code_sha256=sha(__file__), features_sha256=sha(a.out / "features.npz"),
                      phrase_arguments=PHRASE_ARGS,
                      original_clock=True, family_level_label=True, per_phrase_label_replication=False,
                      layout_count=6, devices=["keys", "pad"],
                      excluded_inputs=["title", "md5", "family", "table", "level", "specialist_bpm", "S_scores", "global_pressure", "personal_records"],
                      feature_names=names, elapsed_s=time.monotonic() - start)
    (a.out / "cache-ledger.json").write_text(json.dumps({k: {f: v[f] for f in ('cache_sha256', 'native_rows')} for k, v in values.items()}, indent=2) + "\n")
    a.summary.parent.mkdir(parents=True, exist_ok=True)
    a.summary.write_text(json.dumps(provenance, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: provenance[k] for k in ('charts', 'features', 'native_rows', 'elapsed_s')}))


if __name__ == "__main__":
    main()
