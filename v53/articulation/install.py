"""Install K on a copy of the verified J native tree."""
from pathlib import Path
import shutil
import sys

from cache_k import cache_table

HERE=Path(__file__).resolve().parent
J_CACHE="radar_v53j_9d5b7a9e918a2506_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "points_j.hpp"','#include "points_k.hpp"',1),
                        ("v53::transfer::","v53::articulation::",2)],
        "model44.hpp":[("v53::transfer::score","v53::articulation::score",1)],
        "catalog.hpp":[("charts-v53j.tsv","charts-v53k.tsv",1),
                       (J_CACHE,cache_table(),3),
                       ("        auto v53iModes=",f'''        auto v53jModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{J_CACHE}'");
        if(sqlite3_step(v53jModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {J_CACHE} WHERE mode<>7",entries);
        auto v53iModes=''',1)],
        "tests/separation_check.cpp":[("v53::transfer::score","v53::articulation::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53j.tsv","charts-v53k.tsv",1),
                                       ("radar_v53i_b1be4b01aec91ba0_chart",J_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh J copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("articulation.hpp","model_k.hpp","points_k.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
