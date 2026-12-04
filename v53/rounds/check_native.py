"""Check the six redistributable v44 controls. No player database needed."""
from install_t import cache_table
from probe import table
from install_t import HERE
from pathlib import Path
import subprocess,sys,sqlite3,tempfile,hashlib,zipfile

def main(exe,old,*,here=HERE,cache=cache_table,tag='T'):
    filename=f'charts-v53{tag.lower()}.tsv'
    tab=table(here/'results'/(filename+'.gz'))
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)
        # These reduced regression fixtures retain the original chart IDs in
        # their filenames. Authenticate the actual test archive as in Windows.
        archive=here.parents[1]/'v44/data.zip'
        assert hashlib.sha256(archive.read_bytes()).hexdigest()=='3907a26d935080a0b9a9f24d1f1553913bc448f23dc154a88e34fb20cc7bf454'
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if name.startswith('samples/') and name.endswith('.bms'):
                    z.extract(name,work)
        charts=sorted((work/'samples').glob('*.bms'))
        assert len(charts)==6
        assert all(f.stem in tab for f in charts)
        def replay(name,program):
            temp=work/name;temp.mkdir()
            output=temp/'test.tsv'
            if name in ('timed','summary'):
                with (temp/filename).open('w') as dst:
                    for chart in charts:
                        r=tab[chart.stem]
                        assert r[-1]=='timed'
                        fields=r if name=='timed' else [r[0],*(['0']*8),*r[9:12],'98.65','76.54','summary']
                        print(*fields,sep='\t',file=dst)
            subprocess.run([program,temp,output,*charts],check=True)
            if name!='S':
                with sqlite3.connect(temp/'local.db') as db:
                    count=db.execute(f'SELECT COUNT(*) FROM {cache()} WHERE mode=7').fetchone()[0]
                    assert count==(0 if name=='timed' else 6)
                db.close()
            return [line.split() for line in output.read_text().splitlines()]
        prior=replay('S',old)
        for mode in ('cold','timed','summary'):
            rows=replay(mode,exe)
            for r,b in zip(rows,prior,strict=True):
                t=tab[r[0]]
                assert r[0]==b[0] and r[1:9]==t[1:9] and r[9:11]==[t[13],t[12]] and r[11:]==b[11:],(mode,r,b,t)
            print(mode,len(rows),f'restarts, all axes, both {tag} estimates and density')
if __name__=='__main__':main(*[Path(v).resolve() for v in sys.argv[1:]])
