"""Vary time, clock speed, fingering and header through the native BMS decoder."""
from contrasts import HERE,run,check_m
from pathlib import Path
import sys,tempfile,hashlib,csv
RATES=(75,87,90,105,115,120,123,128,130,135,140,143,150,165,170,180,192,195,210,225,240)
TIMES=(.65,1.37,2,3.7,6,9.175,16,23.65,30,45,60)
PATTERNS={'jack':(1,), 'pair':(3,), 'triple':(7,), 'pivot':(3,5,3,9), 'rotate':(3,5,6),'separate':(3,12,48)}
def main(prior,exe):
    with tempfile.TemporaryDirectory() as tmp:
        cases={}
        def make(masks,n,bpm,k):
            events=[((120+i*12)*k,masks[i%len(masks)]) for i in range(n)]
            data=check_m.controls_f.bms(events).replace(b'#BPM 150',f'#BPM {k*bpm}'.encode())
            path=Path(tmp)/(hashlib.md5(data).hexdigest()+'.bms')
            path.write_bytes(data)
            return path
        for name,masks in PATTERNS.items():
            for bpm in RATES:
                for time in (*TIMES,'same_count','double_header'):
                    n=192 if isinstance(time,str) else 1+round(time*bpm/15)
                    cases[name,bpm,time]=make(masks,n,bpm,2 if time=='double_header' else 1),n
        paths=list(dict.fromkeys(v[0] for v in cases.values()))
        def read(program):
            values={}
            for i in range(0,len(paths),96):values.update(run(program,paths[i:i+96]))
            return values
        o,p=read(prior),read(exe)
        mismatch=0
        with (HERE/'results/sweep.tsv').open('w') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n')
            w.writerow(['pattern','bpm16','requested_seconds_or_test','rows','actual_span_seconds','Q_JACK','Q_CHORD','R_JACK','R_CHORD'])
            for (name,bpm,test),(path,n) in cases.items():
                x,y=o[path],p[path]
                w.writerow([name,bpm,test,n,round(15*(n-1)/bpm,6),*x[3:5],*y[3:5]])
                if test=='double_header':
                    other=p[cases[name,bpm,'same_count'][0]]
                    mismatch+=y[3:5]!=other[3:5]
                if name=='separate':assert y[3:5]==[0.,0.]
        print(len(cases),'header mismatches',mismatch)
        for key,scores in [('Q',o),('R',p)]:
            for name in list(PATTERNS)[:-1]:
                a=3 if name=='jack' else 4
                array=[[scores[cases[name,b,t][0]][a] for t in TIMES] for b in RATES]
                speed=[scores[cases[name,b,'same_count'][0]][a] for b in RATES]
                def falls(rows):
                    d=[b-a for row in rows for a,b in zip(row,row[1:])]
                    return len(d),sum(v<0 for v in d),sum(v==0 for v in d),round(min(d),2)
                print(key,name,'length, rate at same nominal duration, rate at 192 rows',falls(array),falls(list(zip(*array))),falls([speed]))
if __name__=='__main__':main(*sys.argv[1:])
