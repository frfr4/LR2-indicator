"""Install H on a copy of the verified G native tree."""
from pathlib import Path
import shutil
import sys

from cache_id import cache_table

HERE=Path(__file__).resolve().parent
G_CACHE="radar_v53g_46763c6f3ca7fb31_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "points.hpp"','#include "rating.hpp"',1),
                        ("v53::gesture::","v53::fingers::",2),
                        ("v53::measureMotion(frames,chart.notes));","v53::measureMotion(frames,chart.notes),frames);",1)],
        "model44.hpp":[("v53::gesture::score","v53::fingers::score",1)],
        "catalog.hpp":[("charts-v53g.tsv","charts-v53h.tsv",1),
                       (G_CACHE,cache_table(),3),
                       ("        auto v53fModes=",f'''        auto v53gModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{G_CACHE}'");
        if(sqlite3_step(v53gModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {G_CACHE} WHERE mode<>7",entries);
        auto v53fModes=''',1)],
        "tests/separation_check.cpp":[("v53::gesture::score","v53::fingers::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53g.tsv","charts-v53h.tsv",1),
                                       ("radar_v53f_chart",G_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh G copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("fingers.hpp","model_h.hpp","rating.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
