"""Reconcile the archive replay with decoded regression charts and produce the catalog."""
from pathlib import Path
import sys,gzip,hashlib
from units import measured
HERE=Path(__file__).resolve().parent
OUT=HERE/'results'
def load(path):
    rows=[line.split() for line in path.read_text().splitlines()]
    assert len(set(r[0] for r in rows))==len(rows)
    return {r[0]:list(map(float,r[1:])) for r in rows}
def ship(replay,signals,decoded):
    ids,x,meta=measured(signals)
    pending={m for m,s in zip(ids,x) if s[39]>0}
    assert len(pending)==196
    scores=load(replay)
    fixtures=load(decoded)
    assert list(scores)==ids and len(fixtures)==6 and fixtures.keys()<=scores.keys()
    source=HERE.parent/'returns/results/charts-v53o.tsv.gz'
    rows=[r.split('\t') for r in gzip.decompress(source.read_bytes()).decode().splitlines()]
    assert [r[0] for r in rows if r[-1]=='timed']==ids
    for r in rows:
        m=r[0]
        if m not in scores:continue
        v=scores[m]
        assert len(v)==30 and v[:6]==v[6:12] and v[:5]==v[12:17] and v[17]==0
        for i,a in enumerate([0,1,2,3,4,6]):r[1+a]=f'{v[i]:.2f}'
        if m in fixtures:
            for a,val in enumerate(fixtures[m]):
                if a==6 and m in pending:r[7]=f'{val:.2f}'
                assert float(r[1+a])==val,(m,a,r[1+a],val)
            pending.discard(m)
        if m in pending:r[-1]='summary'
    assert len(rows)==6238 and len(pending)==195 and sum(r[-1]=='summary' for r in rows)==3598
    body=''.join('\t'.join(r)+'\n' for r in rows).encode()
    (OUT/'charts-v53p.tsv.gz').write_bytes(gzip.compress(body,mtime=0))
    print(hashlib.sha256(body).hexdigest())
    # Render-only review panel, selected independently of the calibration.
    cases='38f7d300 093a8d66 0e2b662a 209c34ac 447be683 5a9fcb26 66e1cf44 886962d3 c8aea372 dea80337 fad6820e b46b23fa 758dcee3 3594edfd e781889d 0108ff92 0ac2ec9d 517791ce'.split()
    names={k:r['title'] for k,r in zip(ids,meta)}
    with (OUT/'screens.tsv').open('w',encoding='utf8') as f:
        print('md5','title','NOTES','TECH','DELAY','JACK','CHORD','STAMINA','SCRATCH','SOF-LAN','source',sep='\t',file=f)
        for prefix in cases:
            r,=[r for r in rows if r[0].startswith(prefix)]
            print(r[0],names[r[0]],*r[1:9],r[-1],sep='\t',file=f)
if __name__=='__main__':ship(*map(Path,sys.argv[1:]))
