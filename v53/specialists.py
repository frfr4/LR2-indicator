from pathlib import Path
import json,urllib.request
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'OpenLR2/53 public table cross-check'}),timeout=90) as r:return json.loads(r.read(12_000_000).decode('utf-8-sig'))
header=get('https://egret9.github.io/Scramble/header.json')
table=get(header['data_url'])
course=set(k for c in header['course'] for k in c['md5'])
rows={r['md5'].lower():(r['level'],int(r['md5'].lower() in course)) for r in table if len(r.get('md5',''))==32}
assert len(rows)>150
Path('scramble.tsv').write_text(''.join(f'{k}\t{level}\t{grade}\n' for k,(level,grade) in sorted(rows.items())))
