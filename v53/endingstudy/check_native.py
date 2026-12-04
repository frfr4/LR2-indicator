"""개발 원곡군과 게이지 회귀 입력으로 동결 후보의 네이티브 계산을 확인한다."""
import argparse
import csv
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

import numpy as np
from recovery_cv import easy_part
from study import common, coordinates, MODEL, infer, V53
from gauge_controls import check_m


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('replay',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('executable',type=Path)
    args=cli.parse_args()
    out=args.output.resolve()
    frozen=json.loads((out/'frozen_recovery.json').read_text())
    root=out/'checkpoints'/frozen['input_sha256']/('recovery-'+frozen['recovery_script_sha256'])
    path=root/'S_recovery.npz'
    assert hashlib.sha256(path.read_bytes()).hexdigest()==frozen['weights_sha256']
    d=common.load()
    choices,loads=coordinates(d,args.replay)
    sel=d['dev']
    x=choices[0][0][sel]
    cap=loads[sel].mean((1,2))
    f=np.c_[d['F'][0,sel],np.log(cap[:,2]/cap[:,1])]
    with np.load(path) as stored:
        model=tuple(stored[k] for k in ('mean','scale','centers','alpha','price'))
    py=easy_part(infer(x,f,model,MODEL),d['m'])
    with tempfile.TemporaryDirectory(dir=out) as directory:
        work=Path(directory)
        data=work/'weights.txt'
        with data.open('w') as stream:
            print(len(model[2]),file=stream)
            for item in model:
                np.savetxt(stream,np.atleast_2d(item),fmt='%.17g')
        encoded=io.StringIO()
        np.savetxt(encoded,np.c_[x,f],fmt='%.17g')
        program=[str(args.executable.resolve()),str(data)]
        raw=subprocess.check_output(program,text=True,input=encoded.getvalue())
        native=np.fromstring(raw,sep='\n')
        assert len(native)==len(py)==2027
        error=float(np.max(np.abs(native-py)))
        assert error<1.e-8
        samples=V53.parent/'v44/data.zip'
        assert hashlib.sha256(samples.read_bytes()).hexdigest()=='3907a26d935080a0b9a9f24d1f1553913bc448f23dc154a88e34fb20cc7bf454'
        with zipfile.ZipFile(samples) as archive:
            for name in archive.namelist():
                if name.startswith('samples/') and name.endswith('.bms'):
                    archive.extract(name,work)
        paths=sorted((work/'samples').glob('*.bms'))
        assert len(paths)==6
        for n in (16,20,29,30,44,45,59,60,124,125,249,250,499,500,999,1000,1001):
            sample=work/f'notes_{n}.bms'
            sample.write_bytes(check_m.controls_f.bms([(120+12*i,1<<(i%7)) for i in range(n)]))
            paths.append(sample)
        for name,steps in [('front',(6,24)),('end',(24,6)),('even',(15,15))]:
            tick=120
            seq=[]
            for i in range(600):
                seq.append((tick,(3,5,6,9)[i%4]))
                tick+=steps[int(i>=300)]
            sample=work/(name+'.bms')
            sample.write_bytes(check_m.controls_f.bms(seq))
            paths.append(sample)
        with (V53/'fingering/results/total.tsv').open() as stream:
            expected={(r['case'],int(r['TOTAL'])):float(r['HARD']) for r in csv.DictReader(stream,delimiter='\t')}
        output=subprocess.check_output([*program,*map(str,paths)],text=True)
    prior={}
    seen=set()
    counts=Counter()
    for line in output.splitlines():
        name,t,damage,cap,easy,hard=line.split('\t')
        t=int(t)
        damage,cap,easy,hard=map(float,(damage,cap,easy,hard))
        assert (name,t) not in seen
        seen.add((name,t))
        assert np.isfinite(hard) and abs(expected[name,t]-hard)<.0050001
        if t<50:
            assert np.isnan(easy) and np.isnan(cap)
            counts['impossible_rows']+=1
        elif t==50:
            assert np.isposinf(cap) and np.isposinf(easy)
            counts['perfect_only_rows']+=1
        else:
            assert np.isfinite(easy) and np.isfinite(cap)
        if name in prior:
            oldt,oldcap,oldeasy,oldhard,oldloss=prior[name]
            assert t>oldt
            counts['all_adjacent']+=1
            if oldloss==damage:
                counts['same_damage']+=1
                assert abs(oldhard-hard)<1.e-8
            if oldt>50:
                counts['finite_EASY_pairs']+=1
                assert cap<=oldcap+1.e-8 and easy<=oldeasy+1.e-8
        prior[name]=(t,cap,easy,hard,damage)
    assert seen==set(expected) and counts['all_adjacent']==1401
    common.dump(out/'native_recovery.json',{'source':'S_recovery','dev_charts':len(py),
                'weights_sha256':frozen['weights_sha256'],'easy_part_max_abs_difference':error,
                'fixtures':len(prior),'rows':len(seen),'checks':dict(counts)})

if __name__=='__main__':
    main()
