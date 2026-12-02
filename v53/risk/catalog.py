"""Build the distributable native catalog and verify it on recorded and direct paths."""
import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from input_tables import HERE, Cohort, read_rows
from cohort import keyed, lines, PRIMARY

def run(headers,direct,model,out):
    c=Cohort();source=keyed(lines("radar-v53-source/v52/charts-v52.tsv"))
    with tempfile.TemporaryDirectory() as td:
        binary=Path(td)/"table"
        subprocess.run(["c++","-O2","-std=c++17","-I"+str(headers),str(HERE/"replay_table.cpp"),"-o",str(binary)],check=True)
        with tempfile.TemporaryFile(mode="w+") as joined:
            for k,row,m in zip(c.keys,c.base,c.motion):
                joined.write(k+"\t"+"\t".join(map(str,[*row[:8],*m]))+"\n")
            joined.seek(0)
            tables=keyed(subprocess.run([str(binary)],stdin=joined,text=True,capture_output=True,check=True).stdout.splitlines())
    native=keyed(direct.read_text().splitlines())
    crosscheck=read_rows(model)
    arr=np.array([tables[k] for k in c.keys],float)
    py=np.array([[float(v) for key,v in row.items() if key!="md5"] for row in crosscheck])
    if np.max(abs(arr-py))>.011:
        bad=np.unique(np.where(abs(arr-py)>.011)[0]);print("native/Python differences",len(bad),[(c.keys[i],arr[i].tolist(),py[i].tolist()) for i in bad[:4]])
    np.testing.assert_allclose(arr,py,atol=.011,rtol=0)
    assert list(tables)==c.keys and np.array_equal(arr.max(1),c.base[:,:8].max(1))
    assert np.array_equal(arr[:,PRIMARY].max(1),c.base[:,PRIMARY].max(1)) and np.array_equal(arr==0,c.base[:,:8]==0)
    assert np.array_equal(arr[:,[5,7]],c.base[:,[5,7]])
    mismatches=[]
    for md,v in native.items():
        expected=[*tables[md],source[md][12],source[md][11]]
        if np.any(abs(np.array(v[:10],float)-np.array(expected,float))>.005):mismatches.append([md,v[:10],expected])
    if mismatches:raise ValueError(mismatches[:5])
    data="".join(k+"\t"+"\t".join(tables[k]+source[k][8:])+"\n" for k in c.keys).encode()
    (out/"charts-v53.tsv.gz").write_bytes(gzip.compress(data,mtime=0))
    (out/"catalog-check.json").write_text(json.dumps(dict(charts=len(c.keys),direct_and_cache=len(native),
            native_python_max_abs=float(abs(arr-py).max()),direct_max_cents=0,sha256=hashlib.sha256(data).hexdigest()),indent=2)+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("headers","direct","model","out"):p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
