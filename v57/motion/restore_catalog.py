"""Blocked historical script: this entry point must not restore originals.

Automatic approval review denied disclosure of identities derived from the
private 2,835-clock corpus. The current request authorizes no private-2835
disclosure. The separately verified public-2,640 restoration workflow has its
own approval scope and does not authorize this historical private-corpus path.

The exact pre-guard source is preserved privately as
v57-private/motion/blocked-source/restore_catalog.py.original.
Original SHA256: d7b010d573059739844168cfd61f6ffc384d119b78a116a5252d9e4de4e3c334
The unconditional main guard runs before any corpus read or external request.
The unreachable body is historical evidence, not a supported resume command.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
from pathlib import Path
import time
import urllib.request

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
API='https://bms-score-viewer-backend.sayakaisbaka.workers.dev/bms/score/get?md5='
def digest(raw):return hashlib.sha256(raw).hexdigest()

def main(a):
    raise SystemExit(
        'Blocked historical private-corpus restoration: automatic approval '
        'review denied the request. The current request authorizes no '
        'private-2835 disclosure. Public-2640 approval does not apply.'
    )
    private=a.private.resolve()
    if private.is_relative_to(REPO):raise ValueError('Originals must remain private')
    clock=a.clocks.read_bytes();ids=sorted({line.split(None,1)[0].decode() for line in clock.splitlines()})
    if len(ids)!=2835:raise ValueError('Approved clock universe changed')
    originals=private/'catalog-originals';originals.mkdir(parents=True,exist_ok=True)
    request_manifest={'clock_sha256':digest(clock),'sorted_ids_sha256':digest(('\n'.join(ids)+'\n').encode()),'requested_originals':len(ids),'target_files_opened':0,'outside808_truth_opened':False}
    (private/'catalog-original-request.json').write_text(json.dumps(request_manifest,sort_keys=True,indent=2)+'\n')
    def one(md):
        path=originals/(md+'.bms')
        reused=next((p/(md+'.bms') for p in [originals,*a.reuse] if (p/(md+'.bms')).is_file()),None)
        raw=None;error=None
        if reused:raw=reused.read_bytes()
        else:
            for attempt in range(3):
                try:
                    req=urllib.request.Request(API+md,headers={'User-Agent':'OpenLR2 v57 source-clock verification'})
                    with urllib.request.urlopen(req,timeout=30) as response:packed=response.read(16_000_001)
                    if len(packed)>16_000_000:raise ValueError('Oversized source response')
                    raw=base64.b64decode(json.loads(packed)['data'],validate=True);break
                except Exception as e:error=f'{type(e).__name__}: {e}';time.sleep(.25*(attempt+1))
        if raw is None:return {'md5':md,'ok':False,'reason':error}
        if hashlib.md5(raw).hexdigest()!=md:return {'md5':md,'ok':False,'reason':'Original MD5 mismatch','received_sha256':digest(raw)}
        path.write_bytes(raw)
        return {'md5':md,'ok':True,'sha256':digest(raw),'bytes':len(raw),'path':str(path),'reused':bool(reused)}
    rows=[];begin=time.monotonic()
    with (private/'catalog-original-downloads.jsonl').open('w') as log,ThreadPoolExecutor(max_workers=a.workers) as pool:
        tasks={pool.submit(one,md):md for md in ids}
        for future in as_completed(tasks):
            try:r=future.result()
            except Exception as e:r={'md5':tasks[future],'ok':False,'reason':f'{type(e).__name__}: {e}'}
            rows.append(r);log.write(json.dumps(r,sort_keys=True)+'\n');log.flush()
            if len(rows)%100==0 or len(rows)==len(ids):print(json.dumps({'completed':len(rows),'requested':len(ids),'failures':sum(not r['ok'] for r in rows),'elapsed_seconds':round(time.monotonic()-begin,1)}),flush=True)
    rows.sort(key=lambda r:r['md5'])
    output=private/'catalog-originals.json';output.write_text(json.dumps({'request':request_manifest,'rows':rows},sort_keys=True,indent=2)+'\n')
    summary={'schema':'v57-exact-source-restoration-1',**request_manifest,'successful_originals':sum(r['ok'] for r in rows),'failed_originals':sum(not r['ok'] for r in rows),'manifest_sha256':digest(output.read_bytes()),'original_total_bytes':sum(r.get('bytes',0) for r in rows),'source_script_sha256':digest(Path(__file__).read_bytes()),'candidate_fits':0}
    (HERE/'catalog-original-restoration.json').write_text(json.dumps(summary,sort_keys=True,indent=2)+'\n')
    print(json.dumps(summary),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('clocks',type=Path);p.add_argument('private',type=Path);p.add_argument('--workers',type=int,default=4);p.add_argument('--reuse',type=Path,action='append',default=[]);main(p.parse_args())
