"""점유 특징의 6배치×2장비 C++ 동작 대조. 출력은 합성 사례별 집계다."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/"clock"))
from compare import chart, row


def read(exe, path, data):
    path.write_bytes(data)
    table = {}
    for line in subprocess.check_output([exe,path],text=True).splitlines():
        order,device,total,n,suppressed,mirror,*v = line.split("\t")
        table[order,int(device)] = (int(float(total)),int(n),int(suppressed),int(mirror),tuple(map(float,v)))
    if len(table)!=12 or any(len(r[4])!=10 or not all(math.isfinite(x) and x>=0 for x in r[4]) for r in table.values()):
        raise ValueError("비정상적인 합성 특징")
    return table


def custom(name):
    header = ["#PLAYER 1","#BPM 150","#TOTAL 400"]
    if name=="no_holds":
        lines = [row(1,"11",[(0,"01"),(24,"01")]),row(1,"16",[(6,"01")])]
    else:
        lines = [row(1,"51",[(0,"01"),(24,"01")])]
        if name.startswith("return"):
            # 같은 레인의 정확한 해제 시각 누름은 S의 판정 개수에서 제외된다.
            hit = 30 if name=="return_100ms" else 48
            lines.append(row(1,"11",[(24,"01"),(hit,"01"),(72,"01")]))
        elif name=="cross_release":
            lines.append(row(1,"12",[(24,"01")]))
        elif name=="pinned_chord":
            lines.extend(row(1,c,[(12,"01")]) for c in ("12","13"))
    return ("\n".join(header+lines)+"\n").encode()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("openlr2",type=Path)
    headers=(ap.parse_args().openlr2/"LR2/chart_radar").resolve()
    if "radar_v53s_11f9f99114b3356a_chart" not in (headers/"catalog.hpp").read_text():
        ap.error("고정 S 소스가 필요합니다")
    names=("key_short","key_long","key_shorter","deck_short","deck_long","lnobj",
           "no_holds","hold_only","return_100ms","return_400ms","cross_release","pinned_chord")
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)
        exe=work/"holds_check"
        subprocess.run(["c++","-std=c++17","-O2","-I"+str(headers),str(HERE/"check.cpp"),"-o",exe],check=True)
        results={}
        for name in names:
            data=chart(name) if name in names[:6] else custom(name)
            result=read(exe,work/"fixture.bms",data)
            other=read(exe,work/"fixture.bms",data.replace(b"#TOTAL 400",b"#TOTAL 233"))
            if any(a[0]!=400 or other[k][0]!=233 or a[1:]!=other[k][1:] for k,a in result.items()):
                raise ValueError("TOTAL 변경 시 순수 손 비용 변화")
            results[name]=result

    def check(ok,msg):
        if not ok: raise ValueError(msg)
    for key in results["key_long"]:
        def v(name): return results[name][key][4]
        check(v("key_long")==v("lnobj"),"LNOBJ와 전용 LN 채널 불일치")
        check(v("key_long")[0]>v("key_short")[0]>v("key_shorter")[0]>0,"건반 유지 시간")
        check(v("key_short")[1]==v("key_shorter")[1]==0,"다른 타건 전 해제")
        check(v("deck_long")[0]>v("deck_short")[0] and v("deck_short")[4]==0,"스크래치 유지 시간")
        check(v("no_holds")==tuple([0.]*10),"LN 없는 채보의 점유 비용")
        check(math.isclose(v("hold_only")[0],.4,abs_tol=1e-12) and not any(v("hold_only")[1:]),"마지막 LN 꼬리")
        for name,dt in (("return_100ms",.1),("return_400ms",.4)):
            n,suppressed=results[name][key][1:3]
            check((n,suppressed)==(3,1),"해제와 겹치는 동일 레인 헤드 이중 계산")
            check(math.isclose(v(name)[6],math.exp(-dt/.24)/3,abs_tol=1e-12),"해제 뒤 같은 손가락 첫 재타")
            check(not any(v(name)[1:6]),"혼자 재타한 경우 그립 또는 해제 동시비용")
        check(v("cross_release")[1]==0,"해제된 손가락을 고정 상태로 계산")
    check(any(x[4][1]>0 for x in results["key_long"].values()),"한 손 고정 중 타건 부담 누락")
    check(any(x[4][4]>0 and x[3] for x in results["deck_long"].values()),"고정 스크래치 미러 대조")
    check(any(x[4][5]>0 for x in results["cross_release"].values()),"해제 시 다른 손가락의 타건 누락")
    for device in (0,1):
        check(math.isclose(results["pinned_chord"]["1234567",device][4][3],1/3,abs_tol=1e-12),
              "한 손가락 고정 중 다른 두 손가락의 동시 타건")
    check(all(any(r[4][i]>0 for table in results.values() for r in table.values()) for i in range(10)),
          "양성 대조가 없는 점유 특징")
    report={"metrics":["occupied_seconds_per_head","pinned_taps","adjacent_taps","pivot_chords",
                       "scratch_interference","release_with_attack","release_return",
                       "tail_work","peak_work","rms_work"],
            "fixtures":len(names),"conditions_per_fixture":12,"totals":[400,233],
            "exact_head_only_zero_checks":len(names)*12*2,
            "exact_full_physical_reflection_checks":len(names)*12*2,
            "exact_total_invariance_checks":len(names)*12,"cases":{}}
    for name, table in results.items():
        vectors=[v[4] for v in table.values()]
        report["cases"][name]={"heads":next(iter(table.values()))[1],"suppressed":next(iter(table.values()))[2],
            "fixed_scratch_mirror_differences":sum(r[3] for r in table.values()),
            "distinct_vectors":len(set(vectors)),"range_12":[[round(min(x),9),round(max(x),9)] for x in zip(*vectors)]}
        if name in ("key_long","deck_long","pinned_chord"):
            report["cases"][name]["normal_layout"]={label:[round(v,9) for v in table["1234567",j][4]]
                                                     for j,label in enumerate(("keyboard","controller"))}
    print(json.dumps(report,indent=2,ensure_ascii=False))


if __name__=="__main__":
    main()
