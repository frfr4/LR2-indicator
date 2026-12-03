"""Install M over an L.2 checkout. Keep legacy snapshots reproducible."""
from pathlib import Path
import shutil
import sys
from cache_m import HERE, cache_table, parent_cache


def install(root):
    dest = root/"LR2/chart_radar"
    prior = parent_cache()
    assert prior == "radar_v53l2_9c5fdffd6b7b8c55_chart"
    changes = {
        "rating.hpp": [
            ("inline double points(size_t a,const Reading& x) {",
             "inline double rawEffort(size_t a,const Reading& x) {",1),
            ("    const double raw=500.*value;", """    return 500.*value;
}

inline double points(size_t a,const Reading& x) {
    const double raw=rawEffort(a,x);""",1)],
        "sections.hpp": [('#include "upper.hpp"','#include "range_m.hpp"',1),
                         ("v53::upper::","v53::range_m::",2)],
        "model44.hpp": [("v53::upper::score","v53::range_m::score",1)],
        "catalog.hpp": [("charts-v53l2.tsv","charts-v53m.tsv",1),
                        (prior,cache_table(),3),
                        ("        auto v53l1Modes=",f'''        auto v53l2Modes=query(ptr,"SELECT 1 FROM sqlite_master WHERE type='table' AND name='{prior}'");
        if(sqlite3_step(v53l2Modes.get())==SQLITE_ROW)readCache(ptr,"SELECT * FROM {prior} WHERE mode<>7",entries);
        auto v53l1Modes=''',1)],
        "tests/separation_check.cpp": [("v53::upper::score","v53::range_m::score",1)],
        "tests/v47_runtime_check.cpp": [("charts-v53l2.tsv","charts-v53m.tsv",1),
                                        ("radar_v53l1_81a0089d0b75eacf_chart",prior,2)]
    }
    files = {}
    for name,edits in changes.items():
        path = dest/name
        body = path.read_text(encoding="utf8")
        for old,new,count in edits:
            if body.count(old) != count:
                raise ValueError(f"Expected a fresh L.2 checkout at {path} before {old!r}")
            body = body.replace(old,new)
        files[path] = body
    for name in ("range_m.hpp","anchors_m.hpp"):
        shutil.copyfile(HERE/name,dest/name)
    for path,body in files.items():
        path.write_text(body,encoding="utf8")


if __name__ == "__main__":
    install(Path(sys.argv[1]).resolve())
