"""Install the independent N radar on an untouched M checkout."""
from pathlib import Path
import sys,shutil,hashlib
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'range'))
from cache_m import cache_table as parent_cache

def cache_table():
    digest=hashlib.sha256(parent_cache().encode())
    for name in ['open_n.hpp','unit_n.hpp','install.py']:
        digest.update((HERE/name).read_bytes().replace(b'\r\n',b'\n'))
    return 'radar_v53n_'+digest.hexdigest()[:16]+'_chart'

def install(root):
    dest=root/'LR2/chart_radar'
    prior=parent_cache()
    assert prior=='radar_v53m_c63c0fd33f043f72_chart'
    changes={
        'sections.hpp':[('#include "range_m.hpp"','#include "open_n.hpp"',1),('v53::range_m::','v53::open_n::',2)],
        'model44.hpp':[("""    // Legacy scale is used for STAMINA and SOF-LAN only.
    auto result=v47::axisScores(x.human,x,x.scratch,x.stagger);
    const auto movement=v53::range_m::score(x.actions);""","""    Scores result{};
    result[Stamina]=v53::open_n::endurance(x.pattern.stamina);
    result[Soflan]=v53::open_n::reading(x.scrollReading.dose(),v46::visualEnergy(x.scrollReading.context));
    const auto movement=v53::open_n::score(x.actions);""",1)],
        'catalog.hpp':[('charts-v53m.tsv','charts-v53n.tsv',1),(prior,cache_table(),3),
                       ('        auto v53l2Modes=',f"""        auto v53mModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{prior}'");
        if(sqlite3_step(v53mModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {prior} WHERE mode<>7",entries);
        auto v53l2Modes=""",1)],
        'tests/separation_check.cpp':[('v53::range_m::score','v53::open_n::score',1),
            ('    auto expected=inputs;', '''    auto expected=inputs;
    const double work=sections.pattern.stamina/400.;
    const double retained=std::pow(work/.93,4);
    expected[5]=std::round(32000.*work*retained/(1.+retained))/100.;
    expected[7]=std::round(7000.*std::sqrt(sections.scrollReading.dose()*
        v46::visualEnergy(sections.scrollReading.context)))/100.;''',1)],
        'tests/v47_runtime_check.cpp':[('charts-v53m.tsv','charts-v53n.tsv',1),('radar_v53l2_9c5fdffd6b7b8c55_chart',prior,2)]
    }
    files={}
    for name,edits in changes.items():
        path=dest/name
        body=path.read_text(encoding='utf8')
        for old,new,count in edits:
            if body.count(old)!=count:raise ValueError(f'Expected an untouched M file at {path} before {old!r}')
            body=body.replace(old,new)
        files[path]=body
    for name in ('open_n.hpp','unit_n.hpp'):shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():path.write_text(body,encoding='utf8')
if __name__=='__main__':install(Path(sys.argv[1]).resolve())
