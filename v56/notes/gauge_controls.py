"""Actual/default TOTAL counterfactuals; diagnostic only, no learning labels."""
import argparse,gzip,hashlib,json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sha=lambda b:hashlib.sha256(b).hexdigest()
def main(a):
    binary=a.private/'gauge-controls'
    cpp=HERE/'gauge_controls.cpp'
    command=['c++','-std=c++17','-O2','-I',str(a.native/'LR2/chart_radar'),'-I',str(a.native/'dep/sqlite'),str(cpp),'-l:libsqlite3.so.0','-o',str(binary)]
    subprocess.run(command,check=True)
    ids=['adc8062565ea3b203d5953d86c637d1d','90709c02ee7092b30907df62ed3bed40']
    paths=[a.originals/(i+'.bms') for i in ids]
    for md,p in zip(ids,paths):
        if hashlib.md5(p.read_bytes()).hexdigest()!=md:raise ValueError('OriginalMD5 mismatch')
    result=subprocess.run([str(binary),*map(str,paths)],check=True,capture_output=True)
    rows=[json.loads(s) for s in result.stdout.splitlines()]
    if len(rows)!=48:raise ValueError('Incomplete48conditions')
    (a.private/'gauge-controls.jsonl.gz').write_bytes(gzip.compress(result.stdout,mtime=0))
    report={'schema':'v56-notes-gauge-controls-1','originals':[{'md5':md,'sha256':sha(p.read_bytes())} for md,p in zip(ids,paths)],
        'conditions':48,'unique_native_measurements':24,'feature_dimensions':64,
        'source_sha256':sha(cpp.read_bytes()),'binary_sha256':sha(binary.read_bytes()),'raw_sha256':sha(result.stdout),'fits':0}
    (HERE/'gauge-controls-extraction.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('native',type=Path);p.add_argument('private',type=Path);p.add_argument('originals',type=Path);main(p.parse_args())
