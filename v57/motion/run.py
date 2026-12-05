"""Build a read-only native motion probe and retain reproducible private matrices."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shlex
import subprocess

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
CONTROLS=('adc8062565ea3b203d5953d86c637d1d','90709c02ee7092b30907df62ed3bed40')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def dump(path,value):path.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n')

def main(a):
    private=a.private.resolve();native=a.native.resolve()
    if private.is_relative_to(REPO):raise ValueError('Private output must remain outside Git')
    private.mkdir(parents=True,exist_ok=True)
    flags=['c++','-std=c++17','-O2','-I',str(native/'LR2/chart_radar'),'-I',str(native/'dep/sqlite')]
    cpp=HERE/'probe.cpp'
    dep=subprocess.check_output([*flags,'-MM',str(cpp)],text=True)
    dependencies=[Path(p).resolve() for p in shlex.split(dep.replace('\\\n',' ').split(':',1)[1])]
    hashes={('native/'+p.relative_to(native).as_posix()) if p.is_relative_to(native) else 'repository/'+p.relative_to(REPO).as_posix():sha(p) for p in dependencies}
    key=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()
    binary=private/('probe-'+key[:16])
    if not binary.exists():subprocess.run([*flags,str(cpp),'-l:libsqlite3.so.0','-o',str(binary)],check=True)
    if any(sha(p)!=hashes[('native/'+p.relative_to(native).as_posix()) if p.is_relative_to(native) else 'repository/'+p.relative_to(REPO).as_posix()] for p in dependencies):raise ValueError('Source changed while compiling')
    build={'schema':'v57-native-motion-build-1','HEAD':subprocess.check_output(['git','rev-parse','HEAD'],cwd=REPO,text=True).strip(),'binary_sha256':sha(binary),'dependency_sha256':hashes,'Windows_builds':0,'product_changed':False,'actual_fits':0}
    buildpath=HERE/('build-'+key[:16]+'.json')
    if buildpath.exists():
        recorded=json.loads(buildpath.read_text())
        if recorded['binary_sha256']!=build['binary_sha256'] or recorded['dependency_sha256']!=hashes:
            raise ValueError('A frozen build record differs from the current source/binary')
    else:dump(buildpath,build)
    print(json.dumps({'compiled':True,'build':buildpath.name}),flush=True)
    chosen=json.loads((private/'originals.json').read_text())['originals']
    originals=[]
    for r in chosen:
        if sha(r['path'])!=r['sha256']:raise ValueError('Selected original changed')
        originals.append(r['path'])
    control_dir=a.controls.resolve();controls=[control_dir/(md+'.bms') for md in CONTROLS]
    for md,path in zip(CONTROLS,controls):
        if hashlib.md5(path.read_bytes()).hexdigest()!=md:raise ValueError('TOTAL control original changed')
    jobs=[]
    if a.mode in ('full','synthetic'):jobs.append(('synthetic-matrix',[str(binary),'--synthetic']))
    if a.mode in ('full','original'):jobs.append(('original-matrix',[str(binary),*originals]))
    if a.mode in ('full','total'):jobs.append(('total-controls',[str(binary),*map(str,controls)]))
    def work(item):
        name,command=item;path=private/(name+'.jsonl')
        with path.open('wb') as out,(private/(name+'.log')).open('wb') as err:subprocess.run(command,stdout=out,stderr=err,check=True)
        rows=[json.loads(line) for line in path.read_text().splitlines()]
        record={'kind':name,'rows':len(rows),'distinct_original_or_fixture_ids':len({r['id'] for r in rows}),
                'matrix_sha256':sha(path),'build_sha256':sha(buildpath),'source_key':key,'actual_fits':0}
        dump(private/(name+'-manifest.json'),record)
        print(json.dumps(record),flush=True)
        return record
    with ThreadPoolExecutor(max_workers=2) as pool:records=list(pool.map(work,jobs))
    dump(HERE/('extraction-'+a.mode+'-'+key[:16]+'.json'),{'schema':'v57-motion-extraction-1','jobs':records,'source_key':key,'build_file':buildpath.name,'outside808_opened':False,'actual_fits':0})

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('native',type=Path);p.add_argument('private',type=Path);p.add_argument('controls',type=Path)
    p.add_argument('--mode',choices=('full','synthetic','original','total'),default='full');main(p.parse_args())
