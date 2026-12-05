"""Check representative originals against the frozen S/v54 native probes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import numpy as np

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def main(args):
    assert not args.private.resolve().is_relative_to(REPO)
    output=args.private/'baseline';output.mkdir(parents=True,exist_ok=True)
    d=np.load(args.previous/'dataset-corrected/development.npz',allow_pickle=False)
    chosen=json.loads((HERE/'representatives.json').read_text())['selected']
    files=[args.private/'representatives/charts'/(row['md5']+'.bms') for row in chosen]
    final=json.loads((REPO/'v54/integration/results/final.json').read_text())
    rows={}
    for name in ('s','v54'):
        binary=args.tools/name/'product_probe'
        assert sha(binary)==final['builds'][name+'/product_probe']['binary_sha256']
        raw=subprocess.check_output([str(binary),*map(str,files)])
        (output/(name+'-originals.jsonl')).write_bytes(raw)
        rows[name]=[json.loads(line) for line in raw.splitlines()]
    fields=final['gauge_fields_checked_exactly']
    for old,new in zip(rows['s'],rows['v54']):
        assert old['md5']==new['md5'] and all(old[key]==new[key] for key in fields)
    index={str(md):i for i,md in enumerate(d['md'])};delta={}
    for field,key,j in [('gauge_encoded_easy','X',0),('gauge_encoded_hard','X',1),
                        ('gauge_cost_easy','F',0),('gauge_cost_hard','F',1)]:
        delta[field]=max(float(np.abs(np.asarray(row[field])-d[key][j,index[row['md5']]]).max()) for row in rows['s'])
    direct=np.array([row['gauge_unrounded'] for row in rows['s']])
    archived=np.array([d['S'][index[row['md5']]] for row in rows['s']])
    cent=lambda x:np.copysign(np.floor(np.abs(x)*100+.5),x)
    result=dict(schema='v55-gauge-baseline-native-check-1',originals=len(files),
        S_vs_final_v54_gauge_fields_exact=True,fields=fields,
        archived_coordinate_max_absolute_difference=delta,
        archive_to_original_gauge_maximum_absolute_difference=float(np.abs(direct-archived).max()),
        archive_to_original_display_values_different=int((cent(direct)!=cent(archived)).sum()),
        scope='Native S versus final v54 is exact on the ten source-confirmed representatives. Archived training coordinates are approximate to direct source reparse; they are not claimed bit-exact. Candidate and OOF S always share the frozen archived inputs.',
        binary_sha256={name:final['builds'][name+'/product_probe']['binary_sha256'] for name in ('s','v54')},
        source_sha256=sha(Path(__file__)),new_fits=0,outside808_opened=False)
    (HERE/'baseline-native.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(json.dumps({key:result[key] for key in ('originals','S_vs_final_v54_gauge_fields_exact','archive_to_original_gauge_maximum_absolute_difference','archive_to_original_display_values_different')}))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('previous','private','tools'):p.add_argument(name,type=Path)
    main(p.parse_args())
