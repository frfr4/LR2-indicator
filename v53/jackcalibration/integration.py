"""Check the installed JACK source against the frozen research calculation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("installed", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--installed-artifacts", type=Path)
    args = parser.parse_args()
    artifacts = args.installed_artifacts or args.private
    args.output.mkdir(parents=True, exist_ok=True)
    spec = importlib.util.spec_from_file_location("jack_source_install", HERE / "install.py")
    installer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(installer)
    changed = []
    original_files = subprocess.check_output(["rg", "--files", "LR2/chart_radar"], cwd=args.baseline, text=True).splitlines()
    for name in original_files:
        if sha(args.baseline / name) != sha(args.installed / name):
            changed.append(name)
    if sorted(changed) != sorted(installer.BASELINE):
        raise ValueError("Installed source changed an unexpected baseline file")
    for name, expected in installer.BASELINE.items():
        if hashlib.sha256(installer.normalized(args.baseline / name)).hexdigest() != expected:
            raise ValueError("Baseline S was modified")
    helper = args.installed / "LR2/chart_radar/jack_recovery_scope.inl"
    if helper.read_bytes() != installer.scope_source():
        raise ValueError("Installed support implementation differs from evaluated source")
    if installer.install(args.installed):
        raise ValueError("Installer is not idempotent")
    for kind in ("product", "cache"):
        provenance = json.loads((artifacts / (kind + "-build-provenance.json")).read_text())
        binary = artifacts / "installed-tools" / (kind + "_probe")
        if sha(binary) != provenance["binary_sha256"]:
            raise ValueError("Integration binary changed")
        for name, expected in provenance["native_inputs"].items():
            location = args.installed if name.startswith("native/") else REPO
            path = location / name.split("/", 1)[1]
            if sha(path) != expected:
                raise ValueError("Compiled integration dependency changed: " + name)
    route = args.private / "recovery-comparison/input.json"
    data = json.loads(route.read_text())
    records = {}
    source_charts = {c["md5"]: c for c in data["charts"]}
    cache = args.private / "recovery-comparison/cache" / data["build"]["binary_sha256"] / "corpus"
    for md5 in source_charts:
        path = cache / (md5 + ".jsonl")
        meta = json.loads(path.with_suffix(".meta.json").read_text())
        if sha(path) != meta["output_sha256"]:
            raise ValueError("Research reference cache changed")
        records[md5] = json.loads(path.read_text())
    selected = {c["md5"] for c in data["matrix"]}
    selected.add("3544024ea5deff997deb4ce2ce5dbfc2")
    largest_changes = sorted(records, key=lambda k: (records[k]["candidate_jack_unrounded"] - records[k]["jack_unrounded"], k))[:5]
    selected.update(largest_changes)
    # The five largest changes are post-hoc integration fixtures, not a new
    # independent performance or human-judgment evaluation set.
    selection = [{"md5": k, "path": source_charts[k]["path"], "sha256": source_charts[k]["sha256"]}
                 for k in sorted(selected)]
    write(args.output / "selection-private.json", {"charts": selection,
          "purpose": "installed-source equivalence; 29 fixed panel + Qualia + 5 largest native changes"})
    def run(c):
        path = Path(c["path"])
        if sha(path) != c["sha256"]:
            raise ValueError("Original changed")
        result = subprocess.run([str(artifacts / "installed-tools/product_probe"), str(path)],
                                text=True, capture_output=True, check=True, timeout=120)
        actual = json.loads(result.stdout)
        expected = records[c["md5"]]
        if actual["md5"] != c["md5"] or actual["scores"] != expected["candidate"] or \
           actual["jack_unrounded"] != expected["candidate_jack_unrounded"] or \
           actual["gauge_unrounded"] != expected["gauge_unrounded_candidate"] or \
           actual["lamps"] != expected["lamps_candidate"]:
            raise ValueError("Installed native path differs from evaluated research wrapper: " + c["md5"])
        return actual
    with ThreadPoolExecutor(max_workers=4) as pool:
        outputs = list(pool.map(run, selection))
    write(args.output / "native-private.json", outputs)
    qualia = source_charts["3544024ea5deff997deb4ce2ce5dbfc2"]
    result = subprocess.run([str(artifacts / "installed-tools/cache_probe"), str(args.output / "cache-fixture"),
                             qualia["path"], qualia["md5"], installer.cache_table()],
                            text=True, capture_output=True, check=True, timeout=120)
    cache_result = json.loads(result.stdout)
    write(args.output / "cache-result.json", cache_result)
    summary = {"schema": "jack-installed-source-integration-1", "fits_performed": 0,
               "installed_source_matches_research": True, "original_charts_checked": len(outputs),
               "fixed_panel_originals": len(data["matrix"]), "posthoc_fixture_count_before_deduplication": 5,
               "reference_routing_sha256": sha(route), "fixture_selection_sha256": sha(args.output / "selection-private.json"),
               "reference_binary_sha256": data["build"]["binary_sha256"],
               "baseline_unmodified": True, "baseline_files_compared": len(original_files),
               "changed_source_files": changed, "installed_support_verbatim_matches": True,
               "installer_idempotent": True, "cache_table": installer.cache_table(), "cache": cache_result,
               "native_patch_sha256": sha(HERE / "native.patch"), "installer_sha256": sha(HERE / "install.py"),
               "integration_code_sha256": sha(Path(__file__)),
               "product_build_provenance_sha256": sha(artifacts / "product-build-provenance.json"),
               "cache_build_provenance_sha256": sha(artifacts / "cache-build-provenance.json"),
               "windows_game_or_zip_build": False}
    write(args.output / "summary.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
