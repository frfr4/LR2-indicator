"""Install L on a copy of the verified K.1 native tree."""
from pathlib import Path
import shutil
import sys

from cache_l import cache_table

HERE=Path(__file__).resolve().parent
K_CACHE="radar_v53k_233685066e2b01c6_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "points_k.hpp"','#include "field.hpp"',1),
                        ("v53::articulation::","v53::field::",2)],
        "model44.hpp":[("v53::articulation::score","v53::field::score",1)],
        "catalog.hpp":[("charts-v53k.tsv","charts-v53l.tsv",1),
                       (K_CACHE,cache_table(),3),
                       ("        auto v53jModes=",f'''        auto v53kModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{K_CACHE}'");
        if(sqlite3_step(v53kModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {K_CACHE} WHERE mode<>7",entries);
        auto v53jModes=''',1)],
        "tests/separation_check.cpp":[("v53::articulation::score","v53::field::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53k.tsv","charts-v53l.tsv",1),
                                       ("radar_v53j_9d5b7a9e918a2506_chart",K_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh K.1 copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("field.hpp",):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
