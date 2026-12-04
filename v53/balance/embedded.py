"""Keep the track length constant. Shift, interrupt or extend only the demanding part."""
from sweep import PATTERNS,check_m,run,HERE
from pathlib import Path
import csv,sys,tempfile,hashlib
def main(prior,exe):
    with tempfile.TemporaryDirectory() as tmp:
        cases={}
        for name,masks in PATTERNS.items():
            if name=='separate':continue
            for bpm in (90,120,135,150,180,210):
                for duration in (1.37,2,3.7,6,9.175,16,23.65,30,45):
                    n=1+round(duration*bpm/15)
                    ticks=lambda seconds:round(seconds*bpm*.8)
                    for condition,start,pause in [('early',10,0),('off_grid',10.137,0),('late',60,0),('split',10,7.131)]:
                        events=[(ticks(t),1<<i) for i,t in enumerate((0,1,2,3,117,118,120))]
                        events.extend((ticks(start)+j*12+(ticks(pause) if j>=n//2 else 0),masks[j%len(masks)]) for j in range(n))
                        data=check_m.controls_f.bms(sorted(events)).replace(b'#BPM 150',f'#BPM {bpm}'.encode())
                        path=Path(tmp)/(hashlib.md5(data).hexdigest()+'.bms')
                        path.write_bytes(data)
                        cases[name,bpm,duration,condition]=path,n
        paths=[p for p,n in cases.values()]
        def decode(program):
            data={}
            for k in range(0,len(paths),75):data.update(run(program,paths[k:k+75]))
            return data
        o,p=decode(prior),decode(exe)
        with (HERE/'results/embedded.tsv').open('w') as f:
            w=csv.writer(f,delimiter='\t',lineterminator='\n')
            w.writerow(['pattern','bpm16','duration','rows','placement','Q','R'])
            for (name,bpm,t,condition),(path,n) in cases.items():
                a=3 if name=='jack' else 4
                w.writerow([name,bpm,t,n,condition,o[path][a],p[path][a]])
        for tag,version in [('Q',o),('R',p)]:
            shifts=[];rest=[];growth=[];last={}
            for (name,bpm,t,condition),(path,n) in cases.items():
                a=3 if name=='jack' else 4
                s=version[path][a]
                base=version[cases[name,bpm,t,'early'][0]][a]
                if condition=='split':rest.append(round(s-base,2))
                elif condition!='early':shifts.append(round(s-base,2))
                k=name,bpm,condition
                if k in last:growth.append(round(s-last[k],2))
                last[k]=s
            for label,z in [('position',shifts),('split',rest),('extension',growth)]:
                print(tag,label,len(z),sum(v<0 for v in z),sum(v==0 for v in z),sum(v>0 for v in z),min(z),max(z))
if __name__=='__main__':main(*sys.argv[1:])
