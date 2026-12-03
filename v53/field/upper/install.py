"""Install L.2 on a copy of the verified L.1 native tree."""
from pathlib import Path
import shutil
import sys

from cache_top import cache_table

HERE=Path(__file__).resolve().parent
L1_CACHE="radar_v53l1_81a0089d0b75eacf_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "ruler.hpp"','#include "upper.hpp"',1),
                        ("v53::ruler::","v53::upper::",2)],
        "model44.hpp":[("v53::ruler::score","v53::upper::score",1)],
        "catalog.hpp":[("charts-v53l1.tsv","charts-v53l2.tsv",1),
                       (L1_CACHE,cache_table(),3),
                       ("        auto v53lModes=",f'''        auto v53l1Modes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{L1_CACHE}'");
        if(sqlite3_step(v53l1Modes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {L1_CACHE} WHERE mode<>7",entries);
        auto v53lModes=''',1)],
        "tests/separation_check.cpp":[("v53::ruler::score","v53::upper::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53l1.tsv","charts-v53l2.tsv",1),
                                       ("radar_v53l_546d5a35ac6e9421_chart",L1_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh L.1 copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("upper.hpp",):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
