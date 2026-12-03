"""Install L.1 on a copy of the verified L native tree."""
from pathlib import Path
import shutil
import sys

from cache_unit import cache_table

HERE=Path(__file__).resolve().parent
L_CACHE="radar_v53l_546d5a35ac6e9421_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "field.hpp"','#include "ruler.hpp"',1),
                        ("v53::field::","v53::ruler::",2)],
        "model44.hpp":[("v53::field::score","v53::ruler::score",1)],
        "catalog.hpp":[("charts-v53l.tsv","charts-v53l1.tsv",1),
                       (L_CACHE,cache_table(),3),
                       ("        auto v53kModes=",f'''        auto v53lModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{L_CACHE}'");
        if(sqlite3_step(v53lModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {L_CACHE} WHERE mode<>7",entries);
        auto v53kModes=''',1)],
        "tests/separation_check.cpp":[("v53::field::score","v53::ruler::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53l.tsv","charts-v53l1.tsv",1),
                                       ("radar_v53k_233685066e2b01c6_chart",L_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh L copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("ruler.hpp","offset.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
