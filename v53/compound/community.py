"""Extract explicitly named chart tendencies by exact chart identity. Unknown labels stay unknown."""
import argparse
import csv
import gzip
import hashlib
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = {
    "getaji": "https://getaji-bms-library.pages.dev/table_data.json",
    "mochi": "https://raw.githubusercontent.com/mochibms/oraja_difficulty_table/main/SP_BMS/data.json",
}
# Single-key streams, scratched notes and repeated grips have different meanings.
# In particular, a reference to simultaneous keys alone does not establish a chordjack.
WORDS = {
    "NOTES": r"乱打", "DELAY": r"ディレイ", "JACK": r"縦連|微縦",
    "SCRATCH": r"連皿|皿複合|着地", "SIMULTANEOUS": r"同時押|ガチ押", "ANCHOR": r"軸",
}
UNCERTAIN = re.compile(r"[?？]|なし|無し|ない|無い|ではなく|非[ぁ-んァ-ン一-龯]|修正|抜け|ズレ検出")
MANUAL = {
    "wiki-ten": {"426ec16efd28bc5a1cbd6f707a6375f1": {"SIMULTANEOUS", "JACK"}},
    "mallow": {
        "271a8286f788ba1849aa0d2ae24a2df9": {"SIMULTANEOUS"},
        "b12910cdfc2a7838662775b55ded48fb": {"SIMULTANEOUS", "ANCHOR"},
        "2706c01d9cbc702afe0db64d29ab44b5": {"SIMULTANEOUS"},
    },
}


def extract(text):
    tags = set()
    for token in re.split(r"[、,。/;\n]", unicodedata.normalize("NFKC", text)):
        if not UNCERTAIN.search(token):
            for tag, pattern in WORDS.items():
                if re.search(pattern, token):
                    tags.add(tag)
    return tags


def run(inputs):
    with gzip.open(HERE.parent / "risk/results/charts-v53.tsv.gz", "rt") as chart_list:
        ids = {line.split("\t", 1)[0] for line in chart_list}
    result = []
    manifest = {}
    for name, url in SOURCES.items():
        raw = (inputs / (name + ".json")).read_bytes()
        rows = json.loads(raw)
        observed = defaultdict(set)
        for row in rows:
            md = row.get("md5", "").lower()
            if md in ids:
                observed[md].update(extract(row.get("comment") or ""))
        result.extend((md, name, ",".join(sorted(tags))) for md, tags in observed.items() if tags)
        manifest[name] = {"url": url, "snapshot_sha256": hashlib.sha256(raw).hexdigest(),
                          "rows": len(rows), "unique_catalog_matches": len(observed)}
    for source, lookup in MANUAL.items():
        assert set(lookup) <= ids
        result.extend((md, source, ",".join(sorted(tags))) for md, tags in lookup.items())
    manifest["wiki-ten"] = {"url": "https://w.atwiki.jp/bms_progress/pages/579.html"}
    manifest["mallow"] = {"url": "https://note.com/mallow_8th_note/n/nf6d84b93557b"}
    with (HERE / "community-tags.tsv").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(["md5", "source", "mentioned"])
        writer.writerows(sorted(result))
    (HERE / "sources.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    run(parser.parse_args().inputs)
