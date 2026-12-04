"""Paired movement tests through the actual decoder, at several tempos and lengths."""
from contrasts import HERE,check_m,run
import csv,hashlib,sys,tempfile
from pathlib import Path
AXES='NOTES TECH DELAY JACK CHORD STAMINA SCRATCH SOF-LAN'.split()
def cases(bpm,n):
    def seq(keys,gaps=(12,),rest=0,wheel=False,scroll=False):
        tick=120;ev=[]
        for i in range(n):
            ev.append((tick,keys[i%len(keys)]|(128 if wheel and i%2==0 else 0)))
            tick+=gaps[i%len(gaps)]+(rest if (i+1)%32==0 else 0)
        data=check_m.controls_f.bms(ev).replace(b'#BPM 150',f'#BPM {bpm}'.encode())
        if scroll:
            data+=f'#BPM01 {bpm*.5}\n#BPM02 {bpm}\n'.encode()
            for j in range(3,1+tick//192,2):data+=f'#{j:03}08:0{1+(j//2+1)%2}\n'.encode()
        return data
    single=(1,8,2,16,4,32,64)
    hands=(7,16,104,2,21,32,74,1)
    jump=(3,16,36,8,65,2,24,64)
    grip=(3,3,5,5)
    yield 'NOTES','add_chords',seq(single),seq(jump)
    yield 'TECH','vary_rhythm',seq(grip,(18,)),seq(grip,(12,24))
    yield 'DELAY','closer_disjoint',seq(single,(16,)),seq(single,(8,))
    yield 'JACK','repeat_lane',seq(single),seq((1,))
    yield 'CHORD','repeat_grip',seq((3,12,48)),seq((3,))
    yield 'STAMINA','remove_rest',seq(hands,rest=480),seq(hands)
    yield 'SCRATCH','add_deck',seq(jump),seq(jump,wheel=True)
    yield 'SOF-LAN','scroll_change',seq(single),seq(single,scroll=True)
def main(q,r):
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        for n in (96,257,512):
            for bpm in (60,90,120,150,180,210,240):
                seq=list(cases(bpm,n))
                def save(b):
                    f=Path(folder)/(hashlib.md5(b).hexdigest()+'.bms')
                    f.write_bytes(b);return f
                paths={b:save(b) for _,_,a,c in seq for b in (a,c)}
                both=[run(exe,list(paths.values())) for exe in (q,r)]
                for axis,label,a,b in seq:
                    i=AXES.index(axis)
                    rows.append([axis,label,n,bpm,*[v[paths[data]][i] for v in both for data in (a,b)]])
    with (HERE/'results/movement.tsv').open('w') as dst:
        csv.writer(dst,delimiter='\t',lineterminator='\n').writerows([
            ['axis','change','rows','bpm','Q_before','Q_after','R_before','R_after'],*rows])
    for axis in AXES:
        part=[v for v in rows if v[0]==axis]
        print(axis,len(part),*[sum(v[k+1]>v[k] for v in part) for k in (4,6)])
if __name__=='__main__':main(*[Path(p).resolve() for p in sys.argv[1:]])
