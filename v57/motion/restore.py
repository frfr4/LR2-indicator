"""Obtain exact selected originals; do not read targets or predictions."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
API="https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5="

def sha(raw): return hashlib.sha256(raw).hexdigest()

def main(a):
    private=a.private.resolve()
    if private.is_relative_to(REPO):raise ValueError("Originals must stay outside Git")
    selection=json.loads(a.selection.read_text())
    ids=sorted({r['md5'] for group in selection.values() for r in group})
    original_dir=private/'originals';original_dir.mkdir(parents=True,exist_ok=True)
    def one(md):
        path=original_dir/(md+'.bms')
        source=next((p/(md+'.bms') for p in [original_dir,*a.reuse] if (p/(md+'.bms')).is_file()),None)
        if source:raw=source.read_bytes()
        else:
            req=urllib.request.Request(API+md,headers={'User-Agent':'OpenLR2 v57 source-motion diagnostics'})
            with urllib.request.urlopen(req,timeout=30) as stream:data=stream.read(16_000_001)
            if len(data)>16_000_000:raise ValueError('Oversized original')
            raw=base64.b64decode(json.loads(data)['data'],validate=True)
        if hashlib.md5(raw).hexdigest()!=md:raise ValueError('Original MD5 mismatch')
        path.write_bytes(raw)
        try:decoded=raw.decode('utf-8-sig')
        except UnicodeDecodeError:decoded=raw.decode('cp932',errors='replace')
        tags={}
        for line in decoded.splitlines():
            parts=line.strip().split(None,1)
            if len(parts)==2 and parts[0].upper() in ('#TITLE','#SUBTITLE','#ARTIST','#TOTAL','#RANK'):
                tags[parts[0][1:].lower()]=parts[1]
        return dict(md5=md,sha256=sha(raw),bytes=len(raw),source=API+md,path=str(path),tags=tags)
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,ids))
    manifest={'selection_sha256':sha(a.selection.read_bytes()),'originals':rows}
    (private/'originals.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'originals':len(rows),'exact_md5_matches':len(rows),'manifest_sha256':sha((private/'originals.json').read_bytes())}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('selection',type=Path);p.add_argument('private',type=Path)
    p.add_argument('--reuse',type=Path,action='append',default=[]);main(p.parse_args())
