"""Upgrade the native N installation. Retain old caches only for non-7-key modes."""
import hashlib,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'open'))
from install import cache_table as cache_n

def cache_table():
    h=hashlib.sha256(cache_n().encode())
    for p in [HERE/'contact.hpp',Path(__file__)]:
        h.update(p.read_bytes().replace(b'\r\n',b'\n'))
    return 'radar_v53o_'+h.hexdigest()[:16]+'_chart'

def install(root):
    prior=cache_n()
    assert prior=='radar_v53n_8eed42fa55543220_chart'
    dest=root/'LR2/chart_radar'
    changes={
        'sections.hpp':[('#include "open_n.hpp"','#include "contact.hpp"',1),
                        ('v53::open_n::','v53::returns_o::',2)],
        'model44.hpp':[('v53::open_n::score','v53::returns_o::score',1)],
        'catalog.hpp':[('charts-v53n.tsv','charts-v53o.tsv',1),(prior,cache_table(),3),
            ('        auto v53mModes=',f"""        auto v53nModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{prior}'");
        if(sqlite3_step(v53nModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {prior} WHERE mode<>7",entries);
        auto v53mModes=""",1)],
        'tests/separation_check.cpp':[('v53::open_n::score','v53::returns_o::score',1)],
        'tests/v47_runtime_check.cpp':[('charts-v53n.tsv','charts-v53o.tsv',1),
                                      ('radar_v53m_c63c0fd33f043f72_chart',prior,2)]}
    staged={}
    for path,edits in changes.items():
        file=dest/path
        text=file.read_text(encoding='utf8')
        for old,new,n in edits:
            if text.count(old)!=n:raise ValueError(f'Expected an untouched N file at {file} before {old!r}')
            text=text.replace(old,new)
        staged[file]=text
    shutil.copyfile(HERE/'contact.hpp',dest/'contact.hpp')
    for file,text in staged.items():file.write_text(text,encoding='utf8')
if __name__=='__main__':install(Path(sys.argv[1]).resolve())
