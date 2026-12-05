"""Freeze original-song groups before fitting; labels remain outside public Git."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

SEED = 20261205
ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def target(chart):
    labels = chart["labels"]
    if not isinstance(labels, list) or not set(labels) <= {"NOTES", "DELAY"}:
        raise ValueError("Unexpected collector label schema")
    notes, delay = "NOTES" in labels, "DELAY" in labels
    return 1 if notes and not delay else 0 if delay and not notes else None


def memberships(chart):
    return [dict(table=m["name"], level=m["level"], band=m["band"]) for m in chart.get("tables", [])]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--summary", type=Path, required=True)
    a = p.parse_args()
    if a.out.resolve().is_relative_to(ROOT):
        raise ValueError("Per-chart labels and splits must remain outside public Git")
    import numpy as np
    from sklearn.model_selection import StratifiedGroupKFold

    manifest = json.loads(a.manifest.read_text())
    charts = manifest["charts"]
    assert len(charts) == len({r["md5"] for r in charts})
    by_family = defaultdict(list)
    for chart in charts:
        by_family[chart["family"]].append(chart)
    excluded = {}
    for family, rows in by_family.items():
        reasons = set()
        for r in rows:
            if r.get("diagnostic_only"):
                reasons.add("collector_diagnostic")
            if r.get("legacy_family_overlap") == "known_reviewed_family" or r.get("legacy_flags"):
                reasons.add("previously_reviewed_family")
            if r.get("family_link_status") == "unresolved_links" or r.get("family_uncertainty"):
                reasons.add("unresolved_family_links")
            if r["md5"] == "3544024ea5deff997deb4ce2ce5dbfc2":
                reasons.add("qualia_user_example")
        if reasons:
            excluded[family] = sorted(reasons)
    usable = [r for r in charts if r["family"] not in excluded and target(r) is not None]
    families = np.array([r["family"] for r in usable])
    y = np.array([target(r) for r in usable])
    # Registration is a partial chart-level observation, never a phrase label.
    # Five held-out group folds give train/select/confirm = 60/20/20 percent.
    table_combo = ["+".join(sorted({str(x["table"]) for x in memberships(r)})) for r in usable]
    strata = np.array([f"{int(t)}:{s}" for t, s in zip(y, table_combo)])
    counts = Counter(strata)
    strata = np.array([s if counts[s] >= 5 else str(int(t)) for s, t in zip(strata, y)])
    outer = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    outer_fold = np.full(len(usable), -1)
    for f, (_, te) in enumerate(outer.split(np.zeros(len(y)), strata, families)):
        outer_fold[te] = f
    roles = np.array(["confirm" if f == 0 else "select" if f == 1 else "train" for f in outer_fold])
    train_idx = np.flatnonzero(roles == "train")
    inner = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED + 1)
    folds = np.full(len(usable), -1)
    for f, (_, te) in enumerate(inner.split(np.zeros(len(train_idx)), y[train_idx], families[train_idx])):
        folds[train_idx[te]] = f
    rows = []
    assigned = {}
    for i, chart in enumerate(usable):
        assigned[chart["md5"]] = dict(md5=chart["md5"], family=chart["family"],
                                      role=str(roles[i]), fold=int(folds[i]),
                                      target=int(y[i]), exclusion=[])
    for chart in charts:
        if chart["md5"] in assigned:
            rows.append(assigned[chart["md5"]])
        else:
            rows.append(dict(md5=chart["md5"], family=chart["family"], role="diagnostic", fold=-1,
                             target=target(chart), exclusion=excluded.get(chart["family"], ["mixed_or_unobserved"])))
    family_roles = defaultdict(set)
    for r in rows:
        if r["role"] != "diagnostic":
            family_roles[r["family"]].add(r["role"])
    assert all(len(v) == 1 for v in family_roles.values())
    for f in range(5):
        train_families = {r["family"] for r in rows if r["role"] == "train" and r["fold"] != f}
        test_families = {r["family"] for r in rows if r["role"] == "train" and r["fold"] == f}
        assert not train_families & test_families
    a.out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = dict(schema="notesroles-split-v1", seed=SEED, manifest_sha256=digest(a.manifest),
                   semantics="current-training family holdout; not a claim of historical project novelty",
                   target_semantics="NOTES-source-only versus DELAY-source-only registration contrast; other axes are not absent",
                   rows=rows)
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if a.out.exists() and a.out.read_text() != text:
        raise ValueError("Existing frozen split differs; use a new version and record why")
    a.out.write_text(text)
    chart_by_md5 = {r["md5"]: r for r in charts}
    details = {}
    for role in ("train", "select", "confirm", "diagnostic"):
        subset = [r for r in rows if r["role"] == role]
        tables = defaultdict(Counter)
        for r in subset:
            for m in memberships(chart_by_md5[r["md5"]]):
                label = "mixed/unobserved" if r["target"] is None else "NOTES_source" if r["target"] else "DELAY_source"
                tables[str(m["table"])][f"{m.get('band', 'unspecified')}:{label}"] += 1
        details[role] = dict(charts=len(subset), families=len({r["family"] for r in subset}),
                             targets=dict(Counter("mixed/unobserved" if r["target"] is None else "NOTES_source" if r["target"] else "DELAY_source" for r in subset)),
                             tables={k: dict(v) for k, v in tables.items()})
    summary = dict(schema=payload["schema"], seed=SEED, manifest_sha256=digest(a.manifest),
                   split_sha256=digest(a.out), split_code_sha256=digest(__file__),
                   family_overlap=0, roles=details, confirm_evaluations=0,
                   independent_samples="original-song families; layouts and phrases are repeated observations",
                   level_or_table_used_as_model_input=False, per_phrase_label_replication=False,
                   historical_novelty="not established; previous explicitly reviewed families quarantined")
    a.summary.parent.mkdir(parents=True, exist_ok=True)
    a.summary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: {x: v[x] for x in ('charts', 'families', 'targets')} for k, v in details.items()}))


if __name__ == "__main__":
    main()
