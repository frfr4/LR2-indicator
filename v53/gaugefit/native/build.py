"""Build a Linux-only gauge feature exporter and hash its real dependencies."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('native',type=Path);p.add_argument('output',type=Path);p.add_argument('provenance',type=Path)
    a=p.parse_args();native=a.native.resolve();out=a.output.resolve();out.parent.mkdir(parents=True,exist_ok=True)
    repo=Path(__file__).resolve().parents[3];source='v53/gaugefit/native/export.cpp'
    flags=['c++','-std=c++17','-O2','-I',str(native/'LR2/chart_radar'),'-I',str(native/'dep/sqlite')]
    deps=subprocess.check_output([*flags,'-MM',source],cwd=repo,text=True)
    inputs={}
    for name in shlex.split(deps.replace('\\\n',' ').split(':',1)[1]):
        f=Path(name);f=(repo/f).resolve() if not f.is_absolute() else f.resolve()
        if f.is_relative_to(native):key='native/'+f.relative_to(native).as_posix()
        elif f.is_relative_to(repo):key='repository/'+f.relative_to(repo).as_posix()
        else:raise ValueError(f)
        inputs[key]=sha(f)
    subprocess.run([*flags,source,'-l:libsqlite3.so.0','-o',str(out)],cwd=repo,check=True)
    result={'schema':'gaugefit-native-build-1','source':source,
        'base_source_commit':'855497d7d1363360f187e6a786b7bb1fce17c0e2',
        'compiler':subprocess.check_output(['c++','--version'],text=True).splitlines()[0],
        'flags':['-std=c++17','-O2','-l:libsqlite3.so.0'],'inputs':dict(sorted(inputs.items())),
        'build_script_sha256':sha(__file__),'binary_sha256':sha(out),'windows_game_build':False}
    a.provenance.parent.mkdir(parents=True,exist_ok=True);a.provenance.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'dependencies':len(inputs),'binary_sha256':result['binary_sha256']}))

if __name__=='__main__':main()
