"""Make chart-level compound predictions and measure recovery of explicit community mentions."""
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "research"))
from cohort import AXES, PRIMARY, Cohort, keyed


def high(scores, fraction=.8, axes=PRIMARY):
    peak = max(scores[i] for i in axes)
    return tuple(AXES[i] for i in axes if scores[i] > 0 and scores[i] >= fraction * peak)


def mentions():
    by_hash = defaultdict(dict)
    with (HERE / "community-tags.tsv").open() as f:
        for row in csv.DictReader(f, delimiter="\t"):
            by_hash[row["md5"]][row["source"]] = set(row["mentioned"].split(","))
    return by_hash


def write(path, header, rows):
    import io
    stream = io.StringIO()
    out = csv.writer(stream, delimiter="\t", lineterminator="\n")
    out.writerow(header)
    out.writerows(rows)
    data = stream.getvalue().encode()
    path.write_bytes(gzip.compress(data, mtime=0) if path.suffix == ".gz" else data)


def run():
    corpus = Cohort()
    cols = {AXES[i] for i in PRIMARY}
    sources = mentions()
    with gzip.open(HERE.parent / "risk/results/charts-v53.tsv.gz", "rt") as f:
        table = keyed(f.read().splitlines())
    with gzip.open(HERE.parent / "risk/results/chart-support.tsv.gz", "rt") as f:
        supports = {r["md5"]: r for r in csv.DictReader(f, delimiter="\t")}
    rows, references = [], defaultdict(list)
    band = defaultdict(Counter)
    five_axes = tuple(i for i in PRIMARY if AXES[i] != "TECH")
    five_counts = defaultdict(Counter)
    for key, title, labels in zip(corpus.keys, corpus.titles, corpus.labels):
        scores = [float(x) for x in table[key][:8]]
        src = sources[key]
        tagged = set().union(*src.values())
        explicit = tagged & cols
        rated = set(high(scores))
        reg = labels & cols
        pop = int(supports[key]["observed_players"])
        hard = supports[key]["walkure_hard"]
        top = high(scores, 1.)
        groups = ["all"]
        if hard and 3 <= float(hard) < 27:
            groups.append("hard_" + str(int(float(hard))))
            if pop >= 1000:
                groups.append("1000players_hard_3_to_under_27")
        for group in groups:
            for threshold in (.7, .8, .9):
                axes = high(scores, threshold)
                band[group, threshold]["+".join(axes)] += 1
                five_counts[group, threshold]["+".join(high(scores,threshold,five_axes))] += 1
        def save_mentions(name, tags):
            if tags:
                references[name].append((tags, rated, set(top)))
        save_mentions("specialist", reg)
        save_mentions("community", explicit)
        for source, tags in src.items():
            save_mentions(source, tags & cols)
        if "SIMULTANEOUS" in tagged:
            save_mentions("simultaneous_context_CHORD_proxy", {"CHORD"} | explicit)
        rows.append([key, title, pop, hard, "+".join(top), "+".join(high(scores)), len(rated),
                     ",".join(sorted(reg)), ",".join(sorted(src)), ",".join(sorted(tagged)),
                     ",".join(sorted(explicit-rated)), *scores])
    out = HERE / "results"
    out.mkdir(exist_ok=True)
    write(out/"charts.tsv.gz",
          ["md5","title","players","official_hard","primary_winner","strong_axes","n_axes",
           "specialist","source","community_mentions","mentioned_below_80pct",*AXES], rows)
    write(out/"combinations.tsv", ["group","fraction","axes","count"],
          ([g,t,a,n] for (g,t),counts in sorted(band.items()) for a,n in sorted(counts.items())))
    write(out/"five-pattern-combinations.tsv", ["group","fraction","axes","count"],
          ([g,t,a,n] for (g,t),counts in sorted(five_counts.items()) for a,n in sorted(counts.items())))
    def metrics(ref):
        values = {}
        for size in range(1, 6):
            subset = [(wanted, found) for wanted, found, _ in ref if len(wanted)==size]
            values[str(size)] = {"charts":len(subset), "all_mentioned_visible":sum(a<=b for a,b in subset)}
        per_axis = {a: {"mentioned":sum(a in tags for tags,_,_ in ref),
                        "strong":sum(a in tags & found for tags,found,_ in ref),
                        "winner":sum(a in tags & top for tags,_,top in ref)} for a in sorted(cols)}
        return {"by_mentioned_axis_count":values,"per_axis":per_axis}
    (out/"mentions.json").write_text(json.dumps({name:metrics(ref) for name,ref in sorted(references.items())},
                                                ensure_ascii=False,indent=2)+"\n")


if __name__ == "__main__":
    run()
