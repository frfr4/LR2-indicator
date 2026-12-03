"""Append the eight JACK and CHORD checks to the existing N render cases."""
import csv
from pathlib import Path
path=Path("LR2/chart_radar/tests/select_render.cpp")
s=path.read_text(encoding='utf8')
with (Path(__file__).parent/'results/screens.tsv').open(encoding='utf8') as f:
    ids=[r['md5'] for r in csv.DictReader(f,delimiter='\t')]
marker='"open-10"}'
assert len(set(ids))==18 and s.count(marker)==1 and all(md in s for md in ids[:10])
extra=['{"'+md+'","return-'+str(i)+'"}' for i,md in enumerate(ids[10:],11) if md not in s]
s=s.replace(marker,',\n                '.join([marker]+extra))
assert all(md in s for md in ids)
path.write_text(s,encoding='utf8')
