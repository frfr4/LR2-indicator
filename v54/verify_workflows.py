"""Record whether a branch push can start a repository workflow."""
import argparse
import fnmatch
import hashlib
import json
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent


def matches(branch, patterns):
    active = False
    for pattern in patterns:
        if pattern.startswith("!"):
            if fnmatch.fnmatchcase(branch, pattern[1:]):
                active = False
        elif fnmatch.fnmatchcase(branch, pattern):
            active = True
    return active


def check(branch):
    records, active = [], []
    for path in sorted((REPO / ".github/workflows").glob("*.y*ml")):
        raw = path.read_bytes()
        data = yaml.safe_load(raw)
        events = data.get("on", data.get(True, {}))
        run = False
        if isinstance(events, str):
            run = events == "push"
        elif isinstance(events, list):
            run = "push" in events
        elif "push" in events:
            push = events["push"] or {}
            if "branches" in push:
                run = matches(branch, push["branches"])
            elif "branches-ignore" in push:
                run = not matches(branch, push["branches-ignore"])
            else:
                run = "tags" not in push and "tags-ignore" not in push
        name = path.relative_to(REPO).as_posix()
        if run:
            active.append(name)
        records.append({"path": name, "sha256": hashlib.sha256(raw).hexdigest()})
    return {"branch": branch, "workflows_checked": len(records),
            "matching_push_workflows": active, "branch_filter_check_only": True,
            "new_tag_created": False, "workflow_dispatch_requested": False,
            "workflows": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = check(args.branch)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in
                      ("branch", "workflows_checked", "matching_push_workflows")}))
    if result["matching_push_workflows"]:
        raise SystemExit("This branch can start a workflow; inspect before pushing.")
