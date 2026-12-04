"""동결한 공식 표에서 차분을 추출하고, 선택이 끝난 뒤 v53S 레이더를 붙인다."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

SEED = "openlr2-insane-overjoy-radar-blind-20261204-01"
GROUPS = {
    "insane": [(1, 4), (5, 8), (9, 12), (13, 16), (17, 20), (21, 25)],
    "overjoy": [(0, 2), (3, 4), (5, 6), (7, 8)],
}
AXES = ("NOTES", "TECH", "DELAY", "JACK", "CHORD", "STAMINA", "SCRATCH", "SOF-LAN")
VIEWER = "https://bms-score-viewer.pages.dev/view?md5="
EXPECTED = Path(__file__).resolve().parents[1]


def priority(domain, md5):
    return hashlib.sha256(f"{SEED}|{domain}|{md5}".encode()).digest()


def verify_file(path, expected):
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"동결한 입력과 다름: {path.name}")


def choose_charts(root):
    manifest = json.loads((EXPECTED/"results/family-splits.json").read_bytes())
    verify_file(root/"splits.tsv", manifest["split_sha256"])
    with (root/"splits.tsv").open() as f:
        families = {r["md5"]: r["family"] for r in csv.DictReader(f, delimiter="\t")}
    selected = []
    used_families = set()
    for table, bands in GROUPS.items():
        source = root/"tables"/f"{table}.json"
        verify_file(source, manifest["table_sha256"][table])
        rows = json.loads(source.read_bytes().decode("utf-8-sig"))
        for low, high in bands:
            pool = [r for r in rows if r["level"].isdigit() and low <= int(r["level"]) <= high]
            pool.sort(key=lambda r: priority(f"{table}:{low}-{high}",r["md5"]))
            chosen = []
            for row in pool:
                family = families[row["md5"]]
                if family not in used_families:
                    chosen.append((table, row))
                    used_families.add(family)
                if len(chosen) == 3:
                    break
            if len(chosen) != 3:
                raise ValueError(f"{table} {low}~{high} 후보가 부족합니다")
            selected.extend(chosen)
    return sorted(selected, key=lambda item: priority("presentation",item[1]["md5"]))


def write_files(root, out):
    selected = choose_charts(root)
    measure = root/"native.tsv"
    expected = json.loads((EXPECTED/"native/inventory.json").read_bytes())
    verify_file(measure, expected["native_sha256"])
    with measure.open() as f:
        native = {r["md5"]: r for r in csv.DictReader(f, delimiter="\t")}
    out.mkdir(parents=True, exist_ok=True)
    with (out/"blind.csv").open("w",encoding="utf-8-sig",newline="") as blank, \
         (out/"v53s.csv").open("w",encoding="utf-8-sig",newline="") as key:
        form = csv.writer(blank, lineterminator="\n")
        answer = csv.writer(key, lineterminator="\n")
        form.writerow(["번호","곡명과 차분","채보 보기","주축(동률 가능)","함께 강한 축","체감 EASY(선택)","체감 HARD(선택)","메모"])
        answer.writerow(["번호","곡명과 차분","추출표 등급","MD5","S 최고축",*AXES,"S EASY","S HARD"])
        for i,(table,row) in enumerate(selected, 1):
            md5 = row["md5"]
            title = row["title"]
            profile = native[md5]
            scores = [float(profile["axis_"+axis.lower().replace("-","")]) for axis in AXES]
            leaders = " / ".join(axis for axis,v in zip(AXES,scores) if v==max(scores))
            form.writerow([i,title,VIEWER+md5,"","","","",""])
            easy = f"{float(profile['s_easy']):.2f}" if int(float(profile["gauge_easy_available"])) else ""
            hard = f"{float(profile['s_hard']):.2f}"
            answer.writerow([i,title,("★" if table=="insane" else "★★")+row["level"],
                             md5,leaders,*[f"{v:.2f}" for v in scores],easy,hard])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_tabletransfer",type=Path)
    parser.add_argument("destination",type=Path)
    args = parser.parse_args()
    write_files(args.private_tabletransfer,args.destination)
