"""Add the N cases only to the tester after the M screen cases."""
import csv
from pathlib import Path
path=Path("LR2/chart_radar/tests/select_render.cpp")
s=path.read_text(encoding="utf8")
with Path(__file__).with_name('screens.tsv').open(encoding='utf8') as f:
    ids=[r['md5'] for r in csv.DictReader(f,delimiter='\t')]
marker='"compressed-eyes"}'
assert len(set(ids))==10 and s.count(marker)==1
added=['{"'+h+'","open-'+str(i)+'"}' for i,h in enumerate(ids,1) if h not in s]
s=s.replace(marker,',\n                '.join([marker]+added))
assert all(h in s for h in ids)
path.write_text(s,encoding='utf8')
