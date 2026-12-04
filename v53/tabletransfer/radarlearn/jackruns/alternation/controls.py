"""같은 12행·두 대상 레인 각 6타인 두 배열의 실제 S와 교대 특징을 계산한다."""
import argparse
import csv
import itertools
from pathlib import Path
import subprocess

from measure import FIELDS


def build(exe, output):
    commands=[]
    meta=[]
    for family,(a,b) in enumerate(itertools.combinations(range(7),2)):
        free=[k for k in range(7) if k not in (a,b)]
        for form in ('single','chords','anchor'):
            for hz in (3.5,5,7.5,10,12.5,16):
                for flip in (0,1):
                    for name,groups in [('short',(3,3,3,3)),('long',(5,1,1,5))]:
                        masks=[]
                        for i,length in enumerate(groups):
                            side=(i+flip)%2
                            key=1<<(a,b)[side]
                            if form=='chords':
                                key|=1<<free[side]
                            if form=='anchor':
                                key|=1<<free[0]
                            masks.extend([key]*length)
                        assert len(masks)==12 and sum(u==v for u,v in zip(masks,masks[1:]))==8
                        line=' '.join(f'{i/hz:.17g} {mask}' for i,mask in enumerate(masks))
                        commands.append(f'{len(meta)} {line}')
                        meta.append([family,form,hz,flip,name])
    res=subprocess.run([exe,'--game-rows'],input='\n'.join(commands)+'\n',text=True,capture_output=True,check=True)
    records=res.stdout.splitlines()
    assert len(records)==len(meta)
    with output.open('w') as out:
        writer=csv.writer(out,delimiter='\t',lineterminator='\n')
        writer.writerow(['family','form','hz','flip','pattern',*FIELDS,'tech'])
        for i,(label,line) in enumerate(zip(meta,records)):
            key,*features=line.split('\t')
            assert key==str(i) and len(features)==len(FIELDS)+1
            writer.writerow(label+features)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();build(a.exe,a.output)
