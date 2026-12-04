"""Replay real decoder fixtures and note-count boundaries through both gauge heads."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"balance"))
from check_r import check_m
import subprocess,tempfile,io,csv
def main(exe,samples):
    with tempfile.TemporaryDirectory() as tmp:
        cases=sorted(samples.glob('*.bms'))
        assert len(cases)==6
        for n in (16,20,29,30,44,45,59,60,124,125,249,250,499,500,999,1000,1001):
            path=Path(tmp)/('notes_'+str(n)+'.bms')
            path.write_bytes(check_m.controls_f.bms([(120+12*i,1<<(i%7)) for i in range(n)]))
            cases.append(path)
        for label,steps in [('front',(6,24)),('end',(24,6)),('even',(15,15))]:
            tick=120;ev=[]
            for i in range(600):
                ev.append((tick,(3,5,6,9)[i%4]))
                tick+=steps[int(i>=300)]
            path=Path(tmp)/(label+'.bms')
            path.write_bytes(check_m.controls_f.bms(ev));cases.append(path)
        out=subprocess.check_output([exe,*cases],text=True)
        rows=list(csv.DictReader(io.StringIO(out),delimiter='\t'))
        assert len(set(r['case'] for r in rows))==len(cases)
        for r in rows:
            if r['case'].startswith('notes_'):assert int(r['heads'])==int(r['case'][6:])
            if int(r['TOTAL'])<50:assert float(r['EASY'])==-1.
        (HERE/'results/total.tsv').write_text(out)
if __name__=='__main__':main(*[Path(v).resolve() for v in sys.argv[1:]])
