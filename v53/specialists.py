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
from html.parser import HTMLParser
from urllib.parse import urljoin
class Header(HTMLParser):
    location=''
    def handle_starttag(self,tag,atts):
        a=dict(atts)
        if tag=='meta' and a.get('name','').lower()=='bmstable':self.location=a.get('content','')
rows=[]
for label,url in [('notes','https://lets-go-time-hell.github.io/code-stream-table/'),('jack','https://lets-go-time-hell.github.io/mini-jack/'),('delay','https://lets-go-time-hell.github.io/Delay-joy-table/'),('delay','https://wrench616.github.io/Delay/')]:
    with urllib.request.urlopen(url,timeout=45) as r:page=r.read().decode('utf-8-sig',errors='replace')
    parser=Header();parser.feed(page);assert parser.location,url
    head=urljoin(url,parser.location); config=get(head)
    source=urljoin(head,config['data_url'])
    body=get(source);assert len(body)>10,(url,len(body))
    rows.extend((e['md5'].lower(),label,url) for e in body if isinstance(e,dict) and len(e.get('md5',''))==32)
Path('primary.tsv').write_text(''.join('\t'.join(row)+'\n' for row in sorted(set(rows))))
