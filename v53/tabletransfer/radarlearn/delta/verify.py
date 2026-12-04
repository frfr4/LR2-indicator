"""동결 TECH 식을 C++로 재생하고 모든 행과 다른 축을 검산한다."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import tempfile

from train import AXES, HERE, NATIVE_AXES, digest, table


def check(private):
    data = private/'radarlearn-20261204'
    out = data/'delta'
    model = json.loads((out/'model.json').read_text())
    weights = model['coefficients']
    header = [model['transform'], int(model['paired']), model['bank_size'], model['bias'], len(model['columns']),len(weights)]
    result = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp/'model').write_text(' '.join(map(str,header))+'\n'+'\n'.join(model['columns'])+'\n'+'\n'.join(map(str,weights))+'\n')
        binary = tmp/'replay'
        subprocess.run(['c++','-O2','-std=c++17',str(HERE/'replay.cpp'),'-o',str(binary)],check=True)
        for name,native,scored in [('catalog',private/'tabletransfer/native.tsv',out/'predictions.tsv'),
                                   ('external',data/'data/external/native.tsv',out/'external-predictions.tsv')]:
            native_rows = {r['md5']:r for r in table(native)}
            python_rows = {r['md5']:r for r in table(scored)}
            lines = subprocess.check_output([binary,tmp/'model',native],text=True)
            cpp_rows = {md:float(value) for md,value in csv.reader(lines.splitlines(),delimiter='\t')}
            assert cpp_rows.keys()==python_rows.keys()==native_rows.keys()
            maxdiff=max(abs(cpp_rows[md]-float(row['TECH'])) for md,row in python_rows.items())
            same=sum(float(row[a])==float(native_rows[md][orig]) for md,row in python_rows.items()
                     for a,orig in zip(AXES,NATIVE_AXES) if a!='TECH')
            assert maxdiff < 1e-8 and same==len(cpp_rows)*7
            result[name]=dict(rows=len(cpp_rows),max_abs_difference=maxdiff,other_axis_exact=same,
                              predictions_sha256=digest(scored),native_sha256=digest(native))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('private',type=Path)
    print(json.dumps(check(p.parse_args().private),indent=2))
