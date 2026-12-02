from pathlib import Path
import hashlib,shutil,subprocess,sys
sys.path[:0]=['v53','v50']
from collect import fetch_chart
from restore import restore
def main(group,shard):
    hdr=restore();repo=Path.cwd()
    shutil.copyfile('v53/hand53.hpp',hdr/'hand53.hpp')
    subprocess.run(['g++','-O2','-std=c++17','-I'+str(hdr),'v53/export53.cpp','-o','motion'],check=True)
    charts=Path('inputs');charts.mkdir(exist_ok=True)
    from zipfile import ZipFile
    with ZipFile('RadarV40.zip') as z:
        controls={l.split()[0] for l in z.read('tests/test-labels.tsv').decode().splitlines()}
    controls|={r[0] for l in Path('v43/clear-v43.tsv').read_text().splitlines() if (r:=l.split())[3]!='.'}
    controls|={l.split()[0] for l in Path('v51/charts-v51.tsv').read_text().splitlines()}
    eligible={l.split()[0] for l in Path('candidate/v52/charts-v52.tsv').read_text().splitlines()}
    rows=sorted(k for k in eligible if (k in controls)==(group=='measure') and int(k[:8],16)%(4 if group=='measure' else 8)==shard)
    for k in rows:
        p=charts/(k+'.bms')
        if not p.exists():fetch_chart(charts,k)
        if not p.exists() or hashlib.md5(p.read_bytes()).hexdigest()!=k:raise RuntimeError('missing original '+k)
    Path('wanted.txt').write_text('\n'.join(rows)+'\n')
    subprocess.run(['./motion','wanted.txt',str(charts),'motions.tsv'],check=True)
    assert len(Path('motions.tsv').read_text().splitlines())==len(rows)
if __name__=='__main__':main(sys.argv[1],int(sys.argv[2]))
