"""개발군의 원본 검증·시계 일치·레이블 보유 수를 집계한다. 정답 수치는 내보내지 않는다."""

import argparse
import csv
import hashlib
import json
import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np

from recover import REPO, development, split_keys


def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clock_matches(direct, prepared):
    def clock_digest(payload):
        n = int(payload.split(b"\t", 1)[0])
        # 첫 상대시각과 마스크부터 마지막까지 값, 순서와 행 수를 대조한다.
        parts = payload.split(b"\t", n + 1)
        keys = b"\t".join(parts[: n + 1])
        deck = parts[n + 1]
        return hashlib.sha256(keys).digest(), hashlib.sha256(deck).digest()

    with direct.open("rb") as f:
        observed = {
            md.decode(): clock_digest(payload.rstrip(b"\n"))
            for md, payload in (line.split(b"\t", 1) for line in f)
        }
    matched = {}
    with (prepared / "clocks").open("rb") as f:
        for line in f:
            md = line[:32].decode()
            if md in observed:
                payload = line.rstrip(b"\n").split(b"\t", 74)[74]
                archived = clock_digest(payload)
                matched[md] = [a == b for a, b in zip(archived, observed[md])]
    assert set(matched) == set(observed)
    return matched


def run(prepared, root, exe, scope):
    dev, external = split_keys(prepared)
    if scope == "external-clocks":
        keys = sorted(external)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            direct = Path(tmp) / "clocks"
            subprocess.run(
                [str(exe), str(root / "external"), str(direct)],
                input="\n".join(keys) + "\n",
                text=True,
                stdout=subprocess.DEVNULL,
                check=True,
            )
            matches = clock_matches(direct, prepared)
        if set(matches) != external or not all(all(v) for v in matches.values()):
            raise ValueError("외부 원본/보관 시계 불일치")
        return {
            "scope": scope,
            "requested": len(keys),
            "exact_key_clock": sum(v[0] for v in matches.values()),
            "exact_full_clock": sum(v[1] for v in matches.values()),
            "source_clock_sha256": file_sha(prepared / "clocks"),
        }

    rated = development(prepared)
    targets = sorted(
        (dev if scope == "development" else set(rated))
        & {p.stem for p in (root / "charts").glob("*.bms")}
    )
    with np.load(prepared / "s_inputs.npz", allow_pickle=False) as d:
        mask = d["dev"]
        md = d["md"][mask]
        family = dict(zip(md, d["family"][mask]))
        L = d["L"][mask]
        old_heads = dict(zip(md, L[:, 30]))
        old_total = dict(zip(md, L[:, 34]))
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        direct = Path(tmp) / "clocks"
        trace = root / (scope + "-census.tsv")
        with trace.open("w") as out:
            subprocess.run(
                [str(exe), str(root / "charts"), str(direct)],
                input="\n".join(targets) + "\n",
                text=True,
                stdout=out,
                check=True,
            )
        with trace.open() as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        assert [r["md5"] for r in rows] == targets

        matched = clock_matches(direct, prepared)
    rows = [r for r in rows if r["status"] == "ok"]

    def facets(charts):
        groups = Counter(family[r["md5"]] for r in charts)
        seen = [rated[r["md5"]][1] for r in charts if r["md5"] in rated]
        y = np.isfinite(np.array(seen).reshape(-1, 2))
        return {
            "charts": len(charts),
            "families": len(groups),
            "families_with_multiple_charts": sum(n >= 2 for n in groups.values()),
            "easy": int(y[:, 0].sum()),
            "hard": int(y[:, 1].sum()),
            "both": int(y.all(axis=1).sum()),
            "without_ratings": len(charts) - len(seen),
        }

    cohorts = {
        "all": rows,
        "rated": [r for r in rows if r["md5"] in rated],
        "key_LN": [r for r in rows if int(r["key_ln"]) > 0],
        "scratch": [r for r in rows if int(r["scratch"]) > 0],
        "scratch_LN": [r for r in rows if int(r["scratch_ln"]) > 0],
        "any_LN": [r for r in rows if int(r["key_ln"]) + int(r["scratch_ln"]) > 0],
        "tempo_changes": [r for r in rows if int(r["tempo_changes"]) > 0],
        "stops": [r for r in rows if int(r["stops"]) > 0],
    }

    # 같은 원곡 안에서 관측 동작의 유무가 달라지는 차분이 양쪽에 있는지 센다.
    groups_all = Counter(family[r["md5"]] for r in rows)
    sibling_controls = {}
    for name in ("any_LN", "key_LN", "scratch_LN", "scratch", "tempo_changes", "stops"):
        has = Counter(family[r["md5"]] for r in cohorts[name])
        mixed = [f for f in has if has[f] < groups_all[f]]
        sibling_controls[name] = {
            "mixed_families": len(mixed),
            "cross_status_chart_pairs": sum(
                has[f] * (groups_all[f] - has[f]) for f in mixed
            ),
        }

    def provenance(path):
        if not path.exists():
            return []
        with path.open() as f:
            return [r["md5"] for r in csv.DictReader(f, delimiter="\t")]

    archived = provenance(root / "archive-provenance.tsv")
    publisher = provenance(root / "publisher-provenance.tsv")
    viewer = {
        j["md5"]
        for line in (root / "viewer.jsonl").read_text().splitlines()
        if (j := json.loads(line))["status"] == "ok"
    }
    index = {r["md5"]: r for r in rows}
    linked = provenance(root / "author-provenance.tsv")
    for src, ids in [
        ("v53_replay_inputs", archived),
        ("publisher", publisher),
        ("rated_author_link", linked),
        ("score_viewer", viewer),
    ]:
        cohorts[src] = [index[k] for k in sorted(set(ids) & index.keys())]
    for r in rows:
        md = r["md5"]
        if (
            hashlib.md5((root / "charts" / (md + ".bms")).read_bytes()).hexdigest()
            != md
        ):
            raise ValueError("원본 변경")
    summary = {
        "scope": scope,
        "available_targets": len(targets),
        "decoded": len(rows),
        "raw_head_count_equal": sum(
            int(int(r["heads"]) == old_heads[r["md5"]]) for r in rows
        ),
        "raw_total_equal": sum(
            int(float(r["total_raw"]) == old_total[r["md5"]]) for r in rows
        ),
        "effective_total_equal": sum(
            int(float(r["total_effective"]) == old_total[r["md5"]]) for r in rows
        ),
        "exact_key_clock": sum(v[0] for v in matched.values()),
        "exact_full_clock": sum(v[1] for v in matched.values()),
        "same_family_controls": sibling_controls,
        "source_clock_sha256": file_sha(prepared / "clocks"),
        "decoder_census_sha256": file_sha(Path(__file__).with_name("census.cpp")),
        "groups": {name: facets(group) for name, group in cohorts.items()},
    }
    path = root / (scope + "-summary.json")
    path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prepared", type=Path)
    p.add_argument("private_root", type=Path)
    p.add_argument("exe", type=Path)
    p.add_argument(
        "--scope", choices=["rated", "development", "external-clocks"], default="rated"
    )
    a = p.parse_args()
    root = a.private_root.resolve()
    if root.is_relative_to(REPO):
        raise ValueError("비공개 경로가 필요합니다.")
    os.umask(0o077)
    print(json.dumps(run(a.prepared, root, a.exe.resolve(), a.scope), indent=2))
