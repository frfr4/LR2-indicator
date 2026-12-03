"""Same track length and strike speed, varying only the location and duration of a demanding action."""
import argparse
import csv
import hashlib
import subprocess
import tempfile
from pathlib import Path

from audit import write
from duration import analyze, read_events

CHANNELS = ("11","12","13","14","15","18","19","16")


def bms(events):
    rows = {}
    for tick, mask in events:
        bar, pos = divmod(tick,192)
        for i,ch in enumerate(CHANNELS):
            if mask & (1<<i):
                row=rows.setdefault((bar+1,ch),["00"]*192)
                row[pos]="01"
    lines=["#PLAYER 1","#TITLE Time control","#BPM 150","#TOTAL 400","#WAV01 sample.wav"]
    lines.extend(f"#{bar:03}{ch}:"+''.join(row) for (bar,ch),row in sorted(rows.items()))
    return ("\n".join(lines)+"\n").encode()


def controls():
    # 120 ticks/s. Common opening/ending markers keep every chart 150 seconds long.
    markers=[(0,64),(18000,64)]
    def jack(start,seconds):
        return [(start+i*6,1) for i in range(round(20*seconds))]
    cases={str(s)+"s": bms(markers+jack(1200,s)) for s in (.5,6,30,90)}
    steady=jack(1200,90)
    peak_start=1200+45*120
    spike=[(peak_start+3*i,1) for i in range(20)]
    cases["half_peak_on_90s"]=bms(markers+[e for e in steady if not peak_start<=e[0]<peak_start+60]+spike)
    cases["off_grid_half"]=bms(markers+jack(1215,.5))
    cases["15x6_with_rest"]=bms(markers+[e for i in range(15) for e in jack(1200+i*960,6)])
    def phrase(start,kind,n=100):
        masks = [3,5,3,9] if kind=="chord" else [1,2,4,8,16,32,64]
        step = [12] if kind=="chord" else [4,20]
        events=[]
        t=start
        for i in range(n):
            events.append((t,masks[i%len(masks)]))
            t+=step[i%len(step)]
        return events
    cases["phases_apart"]=bms(markers+phrase(1200,"chord")+phrase(9600,"split"))
    # Changing grips at staggered timestamps. Same event stream contains both mechanisms.
    cases["phases_together"]=bms(markers+[(t,[3,5,3,9][i%4]) for i,(t,_) in enumerate(phrase(1200,"split"))])
    cases["stream_only"]=bms(markers+[(1200+i*15,1<<(i%7)) for i in range(100)])
    return cases


def run(executable,dest,game=None):
    dest.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp);lookup={}
        for name,data in controls().items():
            md=hashlib.md5(data).hexdigest()
            (root/(md+".bms")).write_bytes(data);lookup[md]=name
        file=root/"events.tsv"
        with file.open("w") as out:
            subprocess.run([str(executable.resolve()),*sorted(root.glob("*.bms"))],stdout=out,check=True)
        inputs=read_events(file)
        if game:
            cache=root/"game-cache"
            cache.mkdir()
            table=root/"catalog.tsv"
            subprocess.run([str(game.resolve()),str(cache),str(table),*sorted(root.glob("*.bms"))],check=True)
            with table.open() as f:
                rendered=sorted(([lookup[row[0]],row[0],*row[1:11]] for row in csv.reader(f,delimiter="\t")))
            assert len(rendered)==len(lookup)
            write(dest/"game-duration-controls.tsv",["case","md5","NOTES","TECH","DELAY","JACK","CHORD",
                  "STAMINA","SCRATCH","SOF-LAN","chart_easy","chart_hard"],rendered)
    rows=[];records={};relationships={}
    for md,events in inputs.items():
        name=lookup[md]
        spans,runs,pairs=analyze(md,events,{"quick_rehits":12.})
        by_width={s[2]:s[3] for s in spans if s[1]=="quick_rehits"}
        rec,=[s for s in runs if s[1]=="quick_rehits" and s[2]=="absolute"]
        pair,=[s for s in pairs if s[1:3]==["split_rows","grip_rows"]]
        relationships[name]=pair[3]
        rows.append([name,md,sum(e[1+6]+e[1+7] for e in events),*[by_width[t] for t in (.5,6.,30.,90.)],
                     rec[6],rec[7],rec[8],pair[3],pair[4]])
        records[name]=(by_width,rec)
    for name,seconds in (("0.5s",.5),("6s",6.),("30s",30.),("90s",90.)):
        profile,rec=records[name]
        assert abs(rec[8]-seconds)<=.5 and rec[6]==1,(name,rec)
    peak_rate,steady_bout=records["half_peak_on_90s"]
    assert peak_rate[.5]>=38 and 19<peak_rate[90]<21 and steady_bout[8]>89.5
    original=records["0.5s"];offset=records["off_grid_half"]
    assert original[0]==offset[0] and abs(original[1][8]-offset[1][8])<1.e-5
    regular=records["90s"][1];broken=records["15x6_with_rest"][1]
    assert broken[6]==15 and broken[8]<6.1 and regular[8]>89.5
    assert abs(broken[7]-regular[7])<5.
    assert relationships["phases_apart"]=="separate" and relationships["phases_together"]=="overlap",relationships
    assert relationships["stream_only"]=="missing_action"
    counts={r[0]:r[2] for r in rows}
    assert counts["90s"]==counts["15x6_with_rest"]
    write(dest/"duration-controls.tsv", ["case","md5","key_heads","peak_0.5s","peak_6s","peak_30s","peak_90s",
          "bouts_at_12_rehits_per_s","total_above_s","longest_above_s","split_grip_relation","split_grip_shared_s"],sorted(rows))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("exe",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("--game",type=Path,help="v52/replay_one built against the shipped C headers")
    args=p.parse_args()
    run(args.exe,args.dest,args.game)
