"""Install J on a copy of the verified I native tree."""
from pathlib import Path
import shutil
import sys

from cache_j import cache_table

HERE=Path(__file__).resolve().parent
I_CACHE="radar_v53i_b1be4b01aec91ba0_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "points_i.hpp"','#include "points_j.hpp"',1),
                        ("v53::together::","v53::transfer::",2),
                        ("v53::measureMotion(frames,chart.notes),frames);",
                         "v53::measureMotion(frames,chart.notes),frames,chart.total);",1)],
        "model44.hpp":[("v53::together::score","v53::transfer::score",1)],
        "catalog.hpp":[("charts-v53i.tsv","charts-v53j.tsv",1),
                       (I_CACHE,cache_table(),3),
                       ("        auto v53hModes=",f'''        auto v53iModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{I_CACHE}'");
        if(sqlite3_step(v53iModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {I_CACHE} WHERE mode<>7",entries);
        auto v53hModes=''',1)],
        "tests/separation_check.cpp":[("v53::together::score","v53::transfer::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53i.tsv","charts-v53j.tsv",1),
                                       ("radar_v53h_784233c53e6a88ca_chart",I_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh I copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("exchange.hpp","repeat.hpp","risk_j.hpp","points_j.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
