"""Install I on a copy of the verified H native tree."""
from pathlib import Path
import shutil
import sys

from cache_i import cache_table

HERE=Path(__file__).resolve().parent
H_CACHE="radar_v53h_784233c53e6a88ca_chart"


def install(root):
    dest=root/"LR2/chart_radar"
    edits={
        "sections.hpp":[('#include "rating.hpp"','#include "points_i.hpp"',1),
                        ("v53::fingers::","v53::together::",2)],
        "model44.hpp":[("v53::fingers::score","v53::together::score",1)],
        "catalog.hpp":[("charts-v53h.tsv","charts-v53i.tsv",1),
                       (H_CACHE,cache_table(),3),
                       ("        auto v53gModes=",f'''        auto v53hModes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{H_CACHE}'");
        if(sqlite3_step(v53hModes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {H_CACHE} WHERE mode<>7",entries);
        auto v53gModes=''',1)],
        "tests/separation_check.cpp":[("v53::fingers::score","v53::together::score",1)],
        "tests/v47_runtime_check.cpp":[("charts-v53h.tsv","charts-v53i.tsv",1),
                                       ("radar_v53g_46763c6f3ca7fb31_chart",H_CACHE,2)]
    }
    files={}
    for name,changes in edits.items():
        path=dest/name
        body=path.read_text()
        for old,new,count in changes:
            if body.count(old)!=count:
                raise RuntimeError(f"Expected a fresh H copy at {path}, mismatch for {old!r}")
            body=body.replace(old,new)
        files[path]=body
    for name in ("together.hpp","scale_i.hpp","points_i.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body)


if __name__=="__main__":
    install(Path(sys.argv[1]).resolve())
