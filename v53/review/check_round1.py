"""Compare the frozen selection and archived C/D scores with the first user ballot."""
import csv
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
AXES = ("NOTES", "DELAY", "JACK", "CHORD", "SCRATCH", "TECH")
FROZEN = "dcd394ea638e3338c4df50224dda7f159b94555818c7b124944a984057c905c6"


def ballot():
    frozen = (HERE / "candidates.json").read_bytes()
    if hashlib.sha256(frozen).hexdigest() != FROZEN:
        raise ValueError("Review ID mapping changed")
    roster = {row["id"]: row for row in json.loads(frozen)}
    seen = set()
    for line in (HERE / "round1.txt").read_text(encoding="utf8").splitlines():
        code, *fields = line.split(" · ")
        chart = roster[code]
        if chart["md5"] in seen:
            raise ValueError("Duplicate judgment " + code)
        seen.add(chart["md5"])
        primary, secondary, notes = [], [], []
        for part in fields:
            if part.startswith("주축 "):
                primary.extend(part[3:].split("+"))
            elif part.startswith("보조 "):
                secondary.extend(part[3:].split("+"))
            else:
                notes.append(part)
                if part == "tech 주축":
                    primary.append("TECH")
                elif part == "tech 보조":
                    secondary.append("TECH")
                elif part.startswith("delay의 정석"):
                    primary.append("DELAY")
        roles = primary + secondary
        if not set(roles) <= set(AXES) or len(set(roles)) != len(roles):
            raise ValueError("Invalid judgment " + code)
        yield chart, primary, secondary, " · ".join(notes)


def audit():
    with gzip.open(HERE.parent / "etterna/results/charts.tsv.gz", "rt", encoding="utf8") as f:
        catalog = {r["md5"]: r for r in csv.DictReader(f, delimiter="\t")}
    for chart, primary, secondary, memo in ballot():
        row = catalog[chart["md5"]]
        if chart["winner"] != row["candidate_first"] or any(
            value != float(row[axis]) for axis, value in chart["scores"].items()
        ):
            raise ValueError("Score drift " + chart["id"])
        record = {k: chart[k] for k in ("id", "md5", "title", "hard", "official", "players")}
        record.update(primary="+".join(primary), secondary="+".join(secondary), memo=memo,
                      proposal=chart["axis"], C=row["C_first"], D=row["candidate_first"])
        for version, prefix in (("C", "C_"), ("D", "")):
            scores = {ax: float(row[prefix + ax]) for ax in AXES}
            peak = max(scores.values())
            if scores[record[version]] != peak:
                raise ValueError("Inconsistent winner " + chart["id"])
            ordered = sorted(scores, key=scores.get, reverse=True)
            strong = [a for a in ordered if scores[a] > 0 and scores[a] >= .8 * peak]
            record[version + "_strong"] = "+".join(strong)
            record.update({version + "_" + a: scores[a] for a in AXES})
        yield record


def summary(rows):
    known = [r for r in rows if r["primary"]]
    multi = [r for r in known if "+" in r["primary"]]
    for model in ("proposal", "C", "D"):
        hits = [r for r in known if r[model] in r["primary"].split("+")]
        aux = [r for r in known if r[model] in r["secondary"].split("+")]
        print(model, "primary", len(hits), "/", len(known), "secondary", len(aux),
              "other", len(known) - len(hits) - len(aux))
        if model != "proposal":
            covered = sum(set(r["primary"].split("+")) <= set(r[model + "_strong"].split("+"))
                          for r in multi)
            print("  compound coverage", covered, "/", len(multi))
    for ax in AXES:
        true = [r for r in known if ax in r["primary"].split("+")]
        predicted = [r for r in known if r["D"] == ax]
        correct = sum(r["D"] == ax for r in true)
        print(ax, "D primary hits", correct, "predicted", len(predicted), "user", len(true))


if __name__ == "__main__":
    rows = list(audit())
    if len(rows) != 101 or {r["id"] for r in rows if not r["primary"]} != {
        "13-06", "17-11", "23-10", "25-07"
    }:
        raise ValueError("Check the round 1 ballot and its ambiguous entries")
    with (HERE / "round1.tsv").open("w", newline="", encoding="utf8") as dest:
        writer = csv.DictWriter(dest, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    summary(rows)
