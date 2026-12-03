"""Extend only the Windows render test, never the game or shipping table."""
import csv
from pathlib import Path

path = Path("LR2/chart_radar/tests/select_render.cpp")
body = path.read_text(encoding="utf8")
with Path(__file__).with_name("screens.tsv").open(encoding="utf8") as f:
    ids = [r["md5"] for r in csv.DictReader(f,delimiter="\t")]
assert len(set(ids)) == 9
marker = '{"' + ids[7] + '","compressed-eyes"}'
assert body.count(marker) == 1 and ids[6] in body
extra = ['{"' + h + '","screen-' + str(i) + '"}' for i,h in enumerate(ids, 1) if h not in body]
assert len(extra) == 7
path.write_text(body.replace(marker, ",\n                ".join([marker] + extra)),encoding="utf8")
