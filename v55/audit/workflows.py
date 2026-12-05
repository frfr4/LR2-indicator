"""Read branch-push predicates without dispatching or modifying workflows.

Current branch filters are literal names. A newly introduced wildcard branch
filter fails closed and must receive an explicit review rather than silently
using an approximation of GitHub's pattern syntax.
"""
from pathlib import Path
import hashlib
import json
import subprocess
import yaml

REPO = Path(__file__).resolve().parents[2]
BRANCH = "research-v55-representative-errors-20261205"


def literal_match(patterns, branch):
    if not isinstance(patterns, list) or not patterns:
        raise ValueError("Unexpected branch filter")
    matched = False
    for pattern in patterns:
        if not isinstance(pattern, str):
            raise ValueError("Non-string branch predicate")
        negative = pattern.startswith("!")
        value = pattern[1:] if negative else pattern
        if any(char in value for char in "*?[]+\\"):
            raise ValueError("Wildcard branch predicate requires manual review: " + pattern)
        if value == branch:
            matched = not negative
    return matched


def audit(branch=BRANCH):
    workflows = []
    matches, uncertain = [], []
    files = sorted((REPO / ".github/workflows").glob("*.yml"))
    files += sorted((REPO / ".github/workflows").glob("*.yaml"))
    for path in files:
        raw = path.read_bytes()
        data = yaml.load(raw.decode("utf-8-sig"), Loader=yaml.BaseLoader)
        events = data.get("on", {})
        if isinstance(events, str):
            events = {events: {}}
        elif isinstance(events, list):
            events = {event: {} for event in events}
        if not isinstance(events, dict):
            raise ValueError("Unknown event syntax: " + str(path))
        name = path.relative_to(REPO).as_posix()
        record = {"path": name, "sha256": hashlib.sha256(raw).hexdigest(),
                  "events": sorted(events), "matches_branch_push": False}
        if "push" in events:
            push = events["push"] or {}
            record["push_filters"] = push
            try:
                if not isinstance(push, dict):
                    raise ValueError("Unknown push filter syntax")
                if "branches" in push and "branches-ignore" in push:
                    raise ValueError("Conflicting branch filters")
                if "branches" in push:
                    matching = literal_match(push["branches"], branch)
                elif "branches-ignore" in push:
                    matching = not literal_match(push["branches-ignore"], branch)
                elif "tags" in push or "tags-ignore" in push:
                    matching = False
                else:
                    matching = True
                record["matches_branch_push"] = matching
                if matching:
                    matches.append(name)
            except ValueError as error:
                record["requires_manual_review"] = str(error)
                uncertain.append(name)
        workflows.append(record)
    return {"schema": "v55-audit-branch-workflows-1", "branch": branch,
            "source_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip(),
            "workflows_checked": len(workflows), "matching_push_workflows": matches,
            "uncertain_push_workflows": uncertain,
            "branch_filter_check_only": True,
            "path_filters_ignored_conservatively": True,
            "workflow_dispatch_requested": False, "tag_created": False,
            "workflows": workflows}


if __name__ == "__main__":
    record = audit()
    output = Path(__file__).with_name("workflow-check.json")
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: record[key] for key in
                     ("branch", "workflows_checked", "matching_push_workflows", "uncertain_push_workflows")}))
    if record["matching_push_workflows"] or record["uncertain_push_workflows"]:
        raise SystemExit("Research push requires workflow review")
