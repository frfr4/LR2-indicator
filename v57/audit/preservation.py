"""Recheck frozen public history and installed v54 without running any fit."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from workflows import audit as workflow_audit

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
RUNTIME = REPO.parent / "OpenLR2-v54-final"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check():
    baseline_path = HERE / "baseline-manifest.json"
    baseline = json.loads(baseline_path.read_text())
    groups = {
        "released_product": (REPO, baseline["product_source_sha256"]),
        "historical_v53_v56": (REPO, baseline["historical_v53_v56_sha256"]),
        "installed_native_headers": (RUNTIME, baseline["native_header_sha256"]),
        "installed_product": (RUNTIME, baseline["runtime_installed_sha256"]),
    }
    counts, changed = {}, []
    for kind, (root, fingerprints) in groups.items():
        counts[kind] = len(fingerprints)
        for name, expected in fingerprints.items():
            path = root / name
            if not path.exists() or sha(path) != expected:
                changed.append({"group": kind, "path": name})
    install = RUNTIME / "LR2/chart_radar/v54-install.json"
    if sha(install) != baseline["runtime_install_sha256"]:
        changed.append({"group": "installation_record", "path": str(install.relative_to(RUNTIME))})
    frozen = json.loads((HERE / "workflow-check.json").read_text())
    current = workflow_audit()
    old_paths = {item["path"]: item["sha256"] for item in frozen["workflows"]}
    new_paths = {item["path"]: item["sha256"] for item in current["workflows"]}
    for name in sorted(old_paths.keys() | new_paths.keys()):
        if old_paths.get(name) != new_paths.get(name):
            changed.append({"group": "workflows", "path": name})
    counts["workflows"] = len(new_paths)
    passed = not changed and not current["matching_push_workflows"] and not current["uncertain_push_workflows"]
    return {"schema": "v57-product-history-preservation-check-1",
        "checked_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_sha256": sha(baseline_path), "checked_file_counts": counts,
        "changed": changed, "branch_push_matches": current["matching_push_workflows"],
        "uncertain_push_conditions": current["uncertain_push_workflows"], "passed": passed,
        "private_targets_opened": False, "outside808_opened": False, "new_fits": 0,
        "scope": "Public history/product and adopted native source hashes only; no private target/model replay.",
        "audit_source_sha256": sha(Path(__file__))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = check()
    if args.output:
        path = args.output.resolve()
        if not path.is_relative_to(HERE):
            raise ValueError("Preservation result must remain in v57/audit")
        if path.exists():
            raise ValueError("Do not overwrite an earlier preservation record")
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)+"\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit("Frozen product/history or workflow state changed; review required")
