"""Reuse the saved-centre audit with explicit corrected-cohort size guards."""
from pathlib import Path
import hashlib
import json
import sys

REPO = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: check_training_corrected.py <same arguments as audit_training.py>")
    manifest = json.loads((Path(sys.argv[1]) / "manifest.json").read_bytes())
    if manifest["schema"] != "v54-gauge-corrected-development-1":
        raise ValueError("Expected independently identified corrected development cohort")
    n, f = manifest["development_charts"], manifest["development_families"]
    source = REPO / "v53/gaugefit/native/audit_training.py"
    code = source.read_text()
    replacements = {
        "len(d['md']) == 2027": f"len(d['md']) == {n}",
        "len(set(d['family'])) == 1396": f"len(set(d['family'])) == {f}",
        "'development_charts': 2027": f"'development_charts': {n}",
        "'development_families': 1396": f"'development_families': {f}"}
    for before, after in replacements.items():
        if code.count(before) != 1:
            raise ValueError("Preserved centre-audit guard changed: " + before)
        code = code.replace(before, after)
    sys.argv[0] = str(source)
    if "--output" not in sys.argv:
        sys.argv += ["--output", str(Path(__file__).with_name("corrected-training-centres.json"))]
    output = Path(sys.argv[sys.argv.index("--output")+1])
    exec(compile(code, str(source), "exec"), {"__name__": "__main__", "__file__": str(source)})
    report = json.loads(output.read_bytes())
    report["corrected_cohort_adapter_sha256"] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report["corrected_manifest_sha256"] = hashlib.sha256((Path(sys.argv[1]) / "manifest.json").read_bytes()).hexdigest()
    output.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
