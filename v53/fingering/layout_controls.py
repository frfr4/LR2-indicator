"""Test lane order as physical positions and as a literal sequence of key presses."""
from gauge_controls import check_m,Path,sys,tempfile,subprocess,io,csv,HERE
orders=['1234567','7654321','1357246','6427531','1324657','7564231']
speeds=[75,100,125,150,175,200,240]
patterns={'jack':[1],'disjoint':[21,42,85,42],'chord':[21,21,42,42],'pivot':[3,5,9,17,33,65],
    'scratch':[129,6,9,96,133,24,35,64],'stagger':[1,2,4,8,1,32,8,64,4]}
for order in orders+['7531642']:
    patterns[order]=[1<<(int(i)-1) for i in order]

def synthetic_charts(directory, bpms):
    for name,seq in patterns.items():
        events=[(120+12*i,seq[i%len(seq)]) for i in range(336)]
        raw=check_m.controls_f.bms(events)
        assert b'#BPM 150' in raw
        for bpm in bpms:
            path=directory/f'{name}_{bpm}.bms'
            path.write_bytes(raw.replace(b'#BPM 150',f'#BPM {bpm}'.encode()))
            yield path

def main(exe,samples):
    with tempfile.TemporaryDirectory() as tmp:
        paths=sorted(samples.glob('*.bms'));assert len(paths)==6
        paths.extend(synthetic_charts(Path(tmp),speeds))
        out=subprocess.check_output([exe,*paths],text=True)
    rows=list(csv.DictReader(io.StringIO(out),delimiter='\t'))
    fields={(r['case'],r['order']):r for r in rows}
    assert len(fields)==len(rows)==6*len(paths)
    for p in paths:
        assert len({(fields[p.stem,o]['heads'],fields[p.stem,o]['TOTAL']) for o in orders})==1
    for pattern in patterns:
        for o in orders:
            subset=[fields[f'{pattern}_{b}',o] for b in speeds]
            for col in ['JACK','CHORD','kb','controller']:
                data=[float(r[col]) for r in subset]
                assert all(y>=x-1.e-8 for x,y in zip(data,data[1:])),(pattern,o,col,data)
                if (col,pattern) in [('JACK','jack'),('CHORD','chord')]:assert min(data)>0 and data[-1]>data[0]
    for col in ['kb','controller']:
        for name in ['pivot','scratch','1234567']:
            assert len({fields[name+'_150',o][col] for o in orders})>=3
    (HERE/'results/controls.tsv').write_text(out)
    print(len(rows),'decoded layout checks',len(patterns)*len(orders)*(len(speeds)-1),'adjacent speed comparisons')
if __name__=='__main__':
    if sys.argv[1:2]==['--raw-speed']:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([Path(sys.argv[2]).resolve(),*map(str,speeds),'--',
                            *synthetic_charts(Path(tmp),[150])], check=True)
    else:
        main(*[Path(v).resolve() for v in sys.argv[1:]])
