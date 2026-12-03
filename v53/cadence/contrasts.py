"""Play paired BMS patterns through the unmodified game decoder, O then P."""
from check_p import HERE,check_m
from pathlib import Path
import sys,tempfile,subprocess,csv,hashlib
patterns={'one':(1,),'fixed':(3,),'pivot':(3,5,3,9),'rotation':(3,5,6),
          'disjoint':(3,12,48),'wide':(7,),'exchange':(7,11,13,14),
          'stop':(16,1,3,32),'swap':(16,1,6,32),'anchor':(11,5)}
def run(exe,paths):
    data=subprocess.check_output([exe,*paths],text=True)
    result={}
    for path,line in zip(paths,data.splitlines(),strict=True):
        name,*raw=line.split()
        assert path.stem==name and len(raw)==8
        result[path]=list(map(float,raw))
    return result
def main(n,o):
    with tempfile.TemporaryDirectory() as tmp:
        files={}
        for name,masks in patterns.items():
            for gap in (20,15,12,10,8,6,4,3):
                data=check_m.controls_f.bms([(120+i*gap,masks[i%len(masks)]) for i in range(288)])
                path=Path(tmp)/(hashlib.md5(data).hexdigest()+'.bms')
                path.write_bytes(data)
                files[name,gap]=path
        before,after=[run(exe,list(files.values())) for exe in (n,o)]
        with (HERE/'results/contacts.tsv').open('w') as file:
            w=csv.writer(file,delimiter='\t',lineterminator='\n')
            w.writerow(['pattern','rows_per_second','O_JACK','O_CHORD','P_JACK','P_CHORD'])
            for (name,gap),path in files.items():
                a,b=before[path],after[path]
                assert (a[5],a[7])==(b[5],b[7])
                w.writerow([name,120//gap,*a[3:5],*b[3:5]])
        for gap in (20,15,12,10,8,6,4,3):
            z={name:after[files[name,gap]] for name in patterns}
            assert z['one'][4]==z['fixed'][3]==z['wide'][3]==0
            assert z['disjoint'][3]==z['disjoint'][4]==0
            assert z['stop'][3]>z['swap'][3]
            assert z['rotation'][4]>z['rotation'][3]
            assert z['exchange'][4]>z['exchange'][3]
            if gap<=12:
                assert z['wide'][4]>z['fixed'][4]>z['rotation'][4]>z['pivot'][4]
        for name in ('one','stop','fixed','wide','pivot','rotation','exchange'):
            axis=3 if name in ('one','stop') else 4
            data=[after[files[name,gap]][axis] for gap in (20,15,12,10,8,6,4,3)]
            assert all(a<b for a,b in zip(data,data[1:])),(name,data)
        print(len(files),'same-length controls, endurance and scroll unchanged')
if __name__=='__main__':main(*[Path(v).resolve() for v in sys.argv[1:]])
