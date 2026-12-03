"""Install the P radar after the stock O installer. Keep other game modes intact."""
import hashlib,sys,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'returns'))
from install_o import cache_table as cache_o
HEADERS=['span.hpp','units.hpp','unit_p.hpp']
def cache_table():
    h=hashlib.sha256(cache_o().encode())
    for file in [*HEADERS,'native.patch','install_p.py']:
        h.update((HERE/file).read_bytes().replace(b'\r\n',b'\n'))
    return 'radar_v53p_'+h.hexdigest()[:16]+'_chart'
def install(root):
    prior=cache_o()
    assert prior=='radar_v53o_e60e42369b29af7b_chart'
    dest=root/'LR2/chart_radar'
    edits={
       'catalog.hpp':[('charts-v53o.tsv','charts-v53p.tsv',1),(prior,cache_table(),3),
          ('        auto v53nModes=',f"""        auto v53oModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{prior}'");
        if(sqlite3_step(v53oModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {prior} WHERE mode<>7",entries);
        auto v53nModes=""",1)],
       'tests/v47_runtime_check.cpp':[('charts-v53o.tsv','charts-v53p.tsv',1),
                                    ('radar_v53n_8eed42fa55543220_chart',prior,2)]}
    staged={}
    for path,changes in edits.items():
        file=dest/path
        body=file.read_text(encoding='utf8')
        for old,new,n in changes:
            if body.count(old)!=n:raise ValueError(f'Expected clean O in {path} before {old!r}')
            body=body.replace(old,new)
        staged[file]=body
    patch=(HERE/'native.patch').read_bytes().replace(b'\r\n',b'\n')
    for line in patch.decode().splitlines():
        if line.startswith('--- a/'):
            file=root/line[6:]
            file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
    for opts in (['--check'],[]):
        subprocess.run(['git','apply',*opts,'--ignore-space-change','-'],cwd=root,input=patch,check=True)
    for name in HEADERS:shutil.copyfile(HERE/name,dest/name)
    for path,body in staged.items():path.write_text(body,encoding='utf8')
if __name__=='__main__':install(Path(sys.argv[1]).resolve())
