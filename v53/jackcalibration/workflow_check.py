"""Check branch-trigger matching before publishing research-only changes."""
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess
import yaml

REPO = Path(__file__).resolve().parents[2]
branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=REPO, text=True).strip()
checked, matches = [], []
for path in sorted((REPO / ".github/workflows").iterdir()):
    if path.suffix not in (".yml", ".yaml"):
        continue
    value = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    trigger = value.get("on", {})
    active = False
    if isinstance(trigger, str):
        active = trigger == "push"
    elif isinstance(trigger, list):
        active = "push" in trigger
    elif isinstance(trigger, dict) and "push" in trigger:
        rule = trigger["push"]
        if not isinstance(rule, dict):
            active = True
        elif "branches" in rule:
            for pattern in rule["branches"]:
                if pattern.startswith("!"):
                    if fnmatch.fnmatchcase(branch, pattern[1:]):
                        active = False
                elif fnmatch.fnmatchcase(branch, pattern):
                    active = True
        elif "tags" not in rule and "tags-ignore" not in rule:
            active = not any(fnmatch.fnmatchcase(branch, p) for p in rule.get("branches-ignore", []))
    checked.append({"path": path.relative_to(REPO).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    if active:
        matches.append(path.name)
report = dict(branch=branch, workflows_checked=len(checked), matching_push_workflows=matches,
              branch_filter_check_only=True, new_tag_created=False, workflow_dispatch_requested=False,
              workflows=checked)
target = Path(__file__).parent / "results/workflow-check.json"
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: report[k] for k in ("branch", "workflows_checked", "matching_push_workflows")}))
if matches:
    raise SystemExit("Review matching workflows before any branch publication")
