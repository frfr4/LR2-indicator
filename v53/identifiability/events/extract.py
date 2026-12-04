"""S 게임 계산용 파서의 sidecar를 원본/바이너리별로 저장하고 기존 타건 시각과 검산한다."""
import argparse
from collections import defaultdict
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


if not __debug__:
    raise RuntimeError("event verification requires Python without -O")


def packed(x):
    return json.dumps(x,separators=(',',':'),sort_keys=True,allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        name=Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            name.unlink(missing_ok=True)
            raise
    try:
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


def group_heads(notes):
    # v37 aligns adjacent decoded heads within half a microsecond, starting
    # each group at its first head. Tail times remain full-precision.
    if not notes:
        return []
    origin=notes[0][1]
    result=[]
    start=origin
    mask=0
    for lane,t,*_ in notes:
        if t>start+.0000005:
            result.append([round((start-origin)*1e6),mask & 127,int(bool(mask & 128))])
            start=t
            mask=0
        mask|=1<<lane
    result.append([round((start-origin)*1e6),mask & 127,int(bool(mask & 128))])
    return result


def check(data,legacy):
    notes=data['notes']; edges=data['edges']
    assert data['version']==1 and data['mode']==7
    assert len(notes)==len({(row[1],row[0]) for row in notes})
    assert all((a[1],a[0])<(b[1],b[0]) for a,b in zip(notes,notes[1:]))
    occupied=[float('-inf')]*8
    projected=defaultdict(lambda:[0,0,0])
    counts=[0]*2
    for lane,t,end,beat,judged in notes:
        assert 0<=lane<8 and t<=end and judged==int(t>occupied[lane])
        if not judged:
            continue
        occupied[lane]=end
        projected[t][0]|=1<<lane
        if end>t:
            projected[t][1]|=1<<lane
            projected[end][2]|=1<<lane
            counts[lane==7]+=1
    assert data['gauge_heads']==sum(row[-1] for row in notes)
    assert len(edges)==len(projected)
    held=0
    for (t,(heads,starts,releases)),row in zip(sorted(projected.items()),edges):
        before=held
        held=(held&~releases)|starts
        assert row==[t,heads,starts,releases,before,held]
    assert held==0
    keys,full=legacy
    assert full==group_heads(notes)
    assert keys==[r[:2] for r in group_heads([n for n in notes if n[0]!=7])]
    return dict(objects=len(notes),judged=data['gauge_heads'],key_holds=counts[0],scratch_holds=counts[1],
                scratch_heads=sum(bool(e[1]&128) for e in edges),release_only_rows=sum(bool(e[3]) and not e[1] for e in edges),
                keys_while_scratch_held=sum((e[1]&127).bit_count() for e in edges if e[4]&128 and not e[3]&128),
                key_heads_during_key_hold=sum((e[1]&127).bit_count() for e in edges if (e[4]&~e[3])&127),
                suppressed_heads=len(notes)-data['gauge_heads'])


def archive_hashes(path,ids):
    found={}
    if path:
        with path.open() as src:
            for line in src:
                md=line.split(None,1)[0]
                if md not in ids:
                    continue
                v=line.split()
                n=int(v[74]); j=75+2*n; m=int(v[j])
                assert md not in found and len(v)==j+1+3*m
                keyboard=[list(map(int,v[k:k+2])) for k in range(75,j,2)]
                full=[list(map(int,v[k:k+3])) for k in range(j+1,len(v),3)]
                found[md]=sha(packed([keyboard,full]))
    return found


def run(exe, target, files, clocks=None, require_match=False):
    exe=exe.resolve()
    binary_sha256=sha(exe.read_bytes())
    verifier_sha256=sha(Path(__file__).read_bytes())
    target=target/binary_sha256/verifier_sha256
    target.mkdir(parents=True,exist_ok=True,mode=0o700)
    selected={}
    for f in files:
        if f.is_dir():
            for p in sorted(f.glob('*.bms')):
                if p.stem in selected: raise ValueError('duplicate chart '+p.stem)
                selected[p.stem]=p
        else:
            if f.stem in selected: raise ValueError('duplicate chart '+f.stem)
            selected[f.stem]=f
    if not selected: raise ValueError('no source charts')
    expected=archive_hashes(clocks,set(selected))
    results={}
    errors={}
    for md,p in sorted(selected.items()):
        try:
            content=p.read_bytes()
            if hashlib.md5(content).hexdigest()!=md: raise ValueError('source MD5 differs from filename')
            fingerprint=sha(content)
            path=target/(md+'.json.gz')
            # One lock covers validation and atomic publication of this version.
            with (target/(md+'.lock')).open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX)
                if path.is_file():
                    data=json.loads(gzip.decompress(path.read_bytes()))
                    if data['source_sha256']!=fingerprint or data['md5']!=md:
                        raise ValueError('cached source identity mismatch')
                else:
                    raw=subprocess.run([exe,p.resolve()],capture_output=True)
                    if raw.returncode: raise ValueError(raw.stderr.decode(errors='replace').strip())
                    data=json.loads(raw.stdout)
                    if data['md5']!=md or sha(p.read_bytes())!=fingerprint:
                        raise ValueError('input changed while extracting')
                    legacy=data.pop('legacy')
                    data['counts']=check(data,legacy)
                    data['source_sha256']=fingerprint
                    data['legacy_sha256']=sha(packed(legacy))
                if require_match and md not in expected: raise ValueError('no archived clock for required comparison')
                if md in expected and expected[md]!=data['legacy_sha256']: raise ValueError('S/archived keyboard or full rows differ')
                if not path.is_file():
                    write_atomic(path,gzip.compress(packed(data),compresslevel=6,mtime=0))
                results[md]=dict(**data['counts'],archive_match=md in expected,sha256=fingerprint)
        except (OSError,ValueError,KeyError,AssertionError) as e:
            errors[md]=str(e) or type(e).__name__
    public=dict(charts=len(results),failed=len(errors),archive_matches=sum(r['archive_match'] for r in results.values()),
                with_key_holds=sum(r['key_holds']>0 for r in results.values()),
                with_scratch_holds=sum(r['scratch_holds']>0 for r in results.values()),
                with_any_hold=sum(r['key_holds']+r['scratch_holds']>0 for r in results.values()))
    for name in next(iter(results.values()),{}):
        if name not in ('sha256','archive_match'): public[name]=sum(r[name] for r in results.values())
    report=dict(summary=public,errors=errors,charts=results,binary_sha256=binary_sha256,verifier_sha256=verifier_sha256)
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('exe',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('sources',type=Path,nargs='+')
    parser.add_argument('--clocks',type=Path)
    parser.add_argument('--require-match',action='store_true')
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    if args.require_match and not args.clocks: parser.error('--require-match requires --clocks')
    report=run(args.exe,args.output,args.sources,args.clocks,args.require_match)
    if args.report: write_atomic(args.report,packed(report)+b'\n')
    print(json.dumps(report['summary'],sort_keys=True))
    for md,reason in report['errors'].items(): print(md,reason)
    raise SystemExit(bool(report['errors']))
