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
    def valid(k):
        p=charts/(k+'.bms')
        return p.is_file() and hashlib.md5(p.read_bytes()).hexdigest()==k
    with ZipFile('v44/data.zip') as z:
        wanted=set(rows)
        for name in z.namelist():
            path=Path(name)
            if name.startswith('samples/') and path.stem in wanted and not valid(path.stem):
                (charts/path.name).write_bytes(z.read(name))
    for k in rows:
        if not valid(k):
            p=charts/(k+'.bms')
            if p.exists():
                b=p.read_bytes();lf=b.replace(b'\r\n',b'\n')
                for variant in (lf,lf.replace(b'\n',b'\r\n'),lf.rstrip(b'\n'),lf.rstrip(b'\n')+b'\n'):
                    if hashlib.md5(variant).hexdigest()==k:p.write_bytes(variant);break
            if not valid(k):
                p.unlink(missing_ok=True);fetch_chart(charts,k)
    missing={k for k in rows if not valid(k)}
    if missing:
        from scan import collect
        root=Path('public-inputs');root.mkdir(exist_ok=True)
        for repository,revision in [('darksabun/darksabun.github.io','8e7f5e49207ee49326c0d3dc75a246506bffb48e'),('TristanDavis97/Sabuns','2df4a9dd2fe8fd215c2c52da7de0ca8380c8f02f')]:
            checkout=root/repository.split('/')[1]
            subprocess.run(['git','init','-q',str(checkout)],check=True)
            subprocess.run(['git','-C',str(checkout),'fetch','--quiet','--depth=1','https://github.com/'+repository,revision],check=True)
            subprocess.run(['git','-C',str(checkout),'checkout','--quiet','FETCH_HEAD'],check=True)
            with ZipFile(root/'wanted.zip','w') as z:z.writestr('charts-v47.tsv',''.join(k+'\n' for k in sorted(missing)))
            for k in missing:(charts/(k+'.bms')).unlink(missing_ok=True)
            collect(root/'wanted.zip',[checkout],charts)
            missing={k for k in missing if not valid(k)}
            if not missing:break
    Path('unavailable.tsv').write_text(''.join(k+'\n' for k in sorted(missing)))
    rows=[k for k in rows if k not in missing]
    # Original files are only a temporary input to native replay; never bundled in the game.
    with ZipFile('replay-inputs.zip','w',compression=8) as z:
        controls=set()
        for fn in ('v51/screens.tsv','v51/st12.tsv','v50/controls.tsv','candidate/v52/overjoy.tsv'):
            controls.update(l.split()[0] for l in Path(fn).read_text().splitlines())
        controls.update(('0629bc4e0f848082baa117a2e41bac5c','aa5641e22516f7ce27eaf3c346f086b3'))
        for k in rows:
            if k in controls or int(k[:8],16)%43==shard:z.write(charts/(k+'.bms'),k+'.bms')
    titles=[]
    for k in rows:
        data=(charts/(k+'.bms')).read_bytes()
        try: body=data.decode('utf-8-sig')
        except UnicodeDecodeError: body=data.decode('cp932',errors='replace')
        title=''
        for line in body.splitlines():
            parts=line.strip().split(None,1)
            if len(parts)==2 and parts[0].upper()=='#TITLE':
                title=' '.join(parts[1].split());break
        titles.append(k+'\t'+title+'\n')
    Path('original-titles.tsv').write_text(''.join(titles),encoding='utf-8')
    Path('wanted.txt').write_text('\n'.join(rows)+'\n')
    subprocess.run(['./motion','wanted.txt',str(charts),'motions.tsv'],check=True)
    assert len(Path('motions.tsv').read_text().splitlines())==len(rows)
if __name__=='__main__':main(sys.argv[1],int(sys.argv[2]))
