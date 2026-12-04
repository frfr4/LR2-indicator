"""합성 시계를 실제 C++ 관측식으로 만들고 주기·길이를 나누어 보존한다."""
import argparse
import subprocess
from pathlib import Path
import numpy as np
from extract import save,sha,write

PATTERNS={
    'single':[1], 'fixed2':[5], 'moving2':[5,80],
    'fixed3':[21], 'moving3':[21,42], 'fixed4':[85],
    'moving4':[85,43,86,45,90,53,106],
    'pivot':[3,5,9,17,33,65], 'disjoint':[3,12,48,65,6,24,96],
}
PAIRS=(('fixed2','moving2'),('fixed3','moving3'),('fixed4','moving4'),('pivot','disjoint'),('single','disjoint'))
SETS={'train':([8,24,64],[.075,.095,.135,.175]),'select':([12,36,72],[.08,.12,.165]),'audit':([10,42,82],[.083,.11,.145])}
def create(out):
    cmds=[];design=[]
    for split,(lengths,gaps) in SETS.items():
        for n in lengths:
            for gap in gaps:
                for kind,seq in PATTERNS.items():
                    name=f'{split}-{n}-{gap}-{kind}'
                    line=' '.join(f'{i*gap:.12g} {seq[i%len(seq)]}' for i in range(n))
                    cmds.append(f'shape {name} {line}\n')
                    design.append((split,n,gap,kind))
    result=subprocess.check_output([out/'probe'],input=''.join(cmds),text=True)
    values=[line.split('\t') for line in result.splitlines() if line.split('\t')[1]=='1234567']
    if len(values)!=len(design):raise ValueError('합성 시계 수 불일치')
    matrix=np.array([v[2:] for v in values],float)
    save(out/'synthetic.npz',design=np.array(design),matrix=matrix)
    write(out/'synthetic.json',{'rows':len(matrix),'probe_sha':sha(out/'probe'),'source_sha':sha(Path(__file__))})
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('work',type=Path);create(p.parse_args().work)
