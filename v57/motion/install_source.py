"""Install source-only v57 timing/support into a fresh isolated include tree.

This never changes the supplied runtime or starts a Windows build. The new
tree is for actual native product-path validation; it is not a released cache.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(a):
    native=a.native.resolve();dest=a.destination.resolve()
    if dest.exists():raise FileExistsError('Use a fresh isolated candidate destination')
    if dest.is_relative_to(native) or native.is_relative_to(dest) or dest.is_relative_to(REPO):raise ValueError('Candidate must be a separate private tree')
    original=native/'LR2/chart_radar';before={p.name:sha(p) for p in original.iterdir() if p.is_file()}
    target=dest/'LR2/chart_radar';target.parent.mkdir(parents=True,exist_ok=True);shutil.copytree(original,target)
    text=(target/'tempo_q.hpp').read_text()
    needle='const auto cost=tempo_q::measure(tempo_q::source(keys),total);'
    entry='namespace chart_radar::v53::returns_o {'
    if text.count(needle)!=1 or text.count(entry)!=1:raise ValueError('Unexpected adopted tempo entry point')
    text=text.replace(entry,'#include "v57_display_source.hpp"\n'+entry)
    text=text.replace(needle,'const auto cost=::chart_radar::v57::source::measure(keys,total);')
    (target/'tempo_q.hpp').write_text(text)
    shutil.copy2(HERE/'display_source.hpp',target/'v57_display_source.hpp')
    shutil.copy2(HERE/'return_support.hpp',target/'v57_return_support.hpp')
    if any(sha(original/name)!=digest for name,digest in before.items()):raise ValueError('Original runtime changed')
    report={'schema':'v57-isolated-source-install-1','HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),
        'adopted_source_root':str(native),'candidate_root':str(dest),'source_before':before,
        'changed_files':{'tempo_q.hpp':sha(target/'tempo_q.hpp'),'v57_display_source.hpp':sha(target/'v57_display_source.hpp'),'v57_return_support.hpp':sha(target/'v57_return_support.hpp')},
        'repository_source':{name:sha(HERE/name) for name in ('install_source.py','display_source.hpp','return_support.hpp')},
        'original_runtime_unchanged':True,'Windows_builds':0,'candidate_coefficients_applied':False,
        'cache_status':'isolated research headers only; old cache identity is not a deployment identity'}
    (dest/'source-install.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print(json.dumps({'candidate_root':str(dest),'manifest_sha256':sha(dest/'source-install.json'),'original_runtime_unchanged':True}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('native',type=Path);p.add_argument('destination',type=Path);main(p.parse_args())
