"""기존 타건 시각 추출기와 S 경로를 동일한 합성 BMS에서 대조한다."""
import argparse
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
V53 = HERE.parents[1]
CASES = (("key_short", "key_long"), ("key_short", "key_shorter"), ("key_long", "lnobj"),
         ("deck_short", "deck_long"), ("key_long", "mine"), ("mine", "mine_damage"),
         ("key_long", "bpm"), ("key_long", "stop"), ("key_long", "scroll"),
         ("random0", "random1"), ("simultaneous", "submicro"))


def row(bar, channel, events):
    cells = ["00"]*96
    for pos, token in events:
        cells[pos] = token
    return f"#{bar:03}{channel}:"+"".join(cells)


def chart(case):
    text = ["#PLAYER 1","#BPM 150","#TOTAL 400","#BPM01 300","#STOP01 48","#SCROLL01 -0.5","#LNOBJ ZZ"]
    deck = case.startswith("deck")
    for bar in range(1,9):
        release = {"key_shorter":2, "key_short":4, "deck_short":4}.get(case, 72)
        channel = "11" if case=="lnobj" else "56" if deck else "51"
        end = "ZZ" if case=="lnobj" else "01"
        text.append(row(bar,channel,[(0,"01"),(release,end)]))
        for c, start in [("12",6), ("13",12), ("15",18)]:
            text.append(row(bar,c,[(p,"01") for p in range(start,96,18)]))
        if case in ("mine","mine_damage"):
            text.append(row(bar,"D1",[(36,"50" if case=="mine_damage" else "01")]))
    for mode, channel in (("bpm","08"),("stop","09"),("scroll","SC")):
        if case==mode:
            text.append(row(4,channel,[(0,"01")]))
    if case.startswith("random"):
        text.extend(["#RANDOM 2","#IF 1",row(4,"14",[(0,"01")]),"#ELSE",
                     row(4,"19",[(6,"01"),(12,"01")]),"#ENDIF","#ENDRANDOM"])
    if case in ("simultaneous","submicro"):
        # 150 BPM에서 이 짧은 마디의 1/96은 0.25마이크로초다.
        text.extend(["#00902:0.000015",row(9,"11",[(0,"01")]),
                     row(9,"19",[(int(case=="submicro"),"01")])])
    return ("\n".join(text)+"\n").encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("openlr2",type=Path,help="v53S 설치 소스")
    args = parser.parse_args()
    headers = args.openlr2.resolve()/"LR2/chart_radar"
    if "radar_v53s_11f9f99114b3356a_chart" not in (headers/"catalog.hpp").read_text():
        parser.error("고정된 v53S 계산 트리가 필요합니다")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, source in [("probe",HERE/"probe.cpp"),("extract",V53/"articulation/extract.cpp")]:
            subprocess.run(["c++","-std=c++17","-O2","-I"+str(headers),str(source),"-o",str(root/name)],check=True)
        paths, clocks = {}, {}
        for c in sorted({key for pair in CASES for key in pair}):
            seed = int(c=="random1")
            path = root/f"{seed:08x}-{c}.bms"
            path.write_bytes(chart(c))
            paths[c] = path
            output = subprocess.check_output([root/"extract",path])
            clocks[c] = output.split(b"\t",1)[1]
        assert paths["random0"].read_bytes()==paths["random1"].read_bytes()
        writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
        fields = "heads key_hold_us deck_hold_us overlapped_onsets changes main_votes main_bpm last_onset_s".split()
        writer.writerow(["a","b","timed_rows_equal",*[x+"_"+s for x in fields for s in ("a","b")],
                         "hands_equal","sequence_equal","motion72_equal","display_axes_equal",
                         "soflan_delta","scratch_delta","raw_easy_delta","raw_hard_delta",
                         "live_deck_hold_rate_a","live_deck_hold_rate_b","decoded_head_lane_beat_time_equal"])
        different_clocks = {("key_long","bpm"),("key_long","stop"),("random0","random1")}
        for a, b in CASES:
            same = clocks[a]==clocks[b]
            if same != ((a,b) not in different_clocks):
                raise ValueError(f"시계 대조 결과 변경 {a}, {b}")
            data = subprocess.check_output([root/"probe",paths[a],paths[b]],text=True).strip().split("\t")
            if same and data[16:18]!=["1","1"]:
                raise ValueError(f"같은 시계의 S 손·순서 요약 불일치 {a}, {b}")
            writer.writerow([a,b,int(same),*data])


if __name__ == "__main__":
    main()
