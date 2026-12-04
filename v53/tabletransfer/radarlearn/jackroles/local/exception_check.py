"""형상 시계의 실제 마이크로초가 달라진 차분은 여섯 배치의 수치 재생으로 확인한다."""
import argparse
import json
from pathlib import Path
import sqlite3


def loads(path):
    with sqlite3.connect("file:"+str(path)+"?mode=ro",uri=True) as db:
        return {k:list(map(float,v.split())) for k,v in db.execute("SELECT md,vals FROM results")}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private",type=Path)
    opts=p.parse_args()
    out=opts.private.resolve()/"jackroles-20261204/local"
    expected=set((out/"clock-exceptions.txt").read_text().splitlines())
    home=loads(out/"home.sqlite");other=loads(out/"other.sqlite")
    if not expected<=home.keys() & other.keys():
        raise SystemExit(f"시계 경계 직접 계산 {len(expected & home.keys() & other.keys())}/{len(expected)}")
    clocks=json.loads((out/"clock-check.json").read_text())
    values=[home[k]+other[k] for k in expected]
    assert all(len(v)==18 for v in values)
    delta=[z for v in values for i in range(0,len(v),3) for z in (v[i+1]-v[i],v[i+2]-v[i+1])]
    covered=6*(clocks["common_knot_ticks_identical_pairs"]+clocks["common_knot_ticks_differ_pairs"])
    report={"total_rate_layout_pairs":covered,"equal_knot_tick_shape_pairs":6*clocks["common_knot_ticks_identical_pairs"],
            "different_knot_tick_shape_pairs":6*clocks["common_knot_ticks_differ_pairs"],
            "directly_replayed_exception_charts":len(expected),"two_speed_pairs_all_layouts_on_exception_charts":len(delta),
            "direct_reversals_on_exception_charts":sum(z<0 for z in delta),"smallest_raw_delta_on_exception_charts":min(delta)}
    (out/"exception-check.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report)


if __name__=="__main__":
    main()
