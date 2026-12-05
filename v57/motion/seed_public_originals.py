"""Reuse local bytes only for identities in the separately verified public catalog."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(raw):return hashlib.sha256(raw).hexdigest()

def main(a):
    spec=importlib.util.spec_from_file_location('public_catalog_source',REPO/'v57/integration/restore_public_catalog.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    ids,public=module.public_ids();allowed=set(ids)
    dest=a.destination.resolve();dest.mkdir(parents=True,exist_ok=True)
    source={};invalid=[]
    for root in a.local:
        for path in root.rglob('*.bms'):
            md=path.stem
            if md not in allowed:continue
            raw=path.read_bytes()
            if hashlib.md5(raw).hexdigest()!=md:invalid.append({'md5':md,'path':str(path),'reason':'local filename MD5 mismatch'});continue
            if md in source and source[md]['sha256']!=sha(raw):raise ValueError('Conflicting local originals')
            source[md]={'path':str(path),'sha256':sha(raw),'bytes':len(raw)}
    copied=present=0
    for md,r in sorted(source.items()):
        raw=Path(r['path']).read_bytes();target=dest/(md+'.bms')
        if target.exists():
            if target.read_bytes()!=raw:invalid.append({'md5':md,'reason':'existing destination differs'});continue
            present+=1;continue
        with tempfile.NamedTemporaryFile(prefix='local-seed-',suffix='.tmp',dir=dest,delete=False) as temp:
            temporary=Path(temp.name);temp.write(raw)
        try:
            try:os.link(temporary,target);copied+=1
            except FileExistsError:
                if target.read_bytes()!=raw:invalid.append({'md5':md,'reason':'concurrent destination differs'})
                else:present+=1
        finally:temporary.unlink()
    private={'public_provenance':public,'sources':source,'issues':invalid}
    (a.private/'local-public-originals.json').write_text(json.dumps(private,sort_keys=True,indent=2)+'\n')
    report={'schema':'v57-local-public-original-reuse-1','public_catalogue_rows':len(ids),'local_matching_exact_originals':len(source),'copied_atomically':copied,'already_present_identical':present,'issues':len(invalid),'network_requests':0,'private_memberships_transmitted':0,'manifest_sha256':sha((a.private/'local-public-originals.json').read_bytes())}
    (HERE/'local-original-reuse.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n');print(json.dumps(report))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);p.add_argument('private',type=Path);p.add_argument('--local',type=Path,action='append',default=[]);main(p.parse_args())
