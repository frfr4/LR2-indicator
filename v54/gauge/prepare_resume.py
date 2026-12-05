"""Run preserved data preparation without rewriting historical public reports.

Only the report destinations are redirected. Feature extraction, auxiliary
estimation and numerical model code execute unchanged from v53/gaugefit/data.
"""
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parents[2]

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("package", "auxiliary"):
        raise SystemExit("usage: prepare_resume.py package|auxiliary <original arguments>")
    kind = sys.argv.pop(1)
    source = REPO / f"v53/gaugefit/data/{kind}.py"
    code = source.read_text()
    names = ("restoration.json", "schema.json") if kind == "package" else ("auxiliary-T1.json",)
    for name in names:
        old = f'(HERE / "{name}")'
        if old not in code:
            raise ValueError("Preserved report destination changed: " + name)
        code = code.replace(old, f'(destination / "{name}")')
    sys.argv[0] = str(source)
    exec(compile(code, str(source), "exec"), {"__name__": "__main__", "__file__": str(source)})
