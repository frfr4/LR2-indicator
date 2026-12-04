"""EO 등록 4키 차분, 원본 MinaCalc 결과, Prism 공개 점수와 실제 노트를 교차 검산한다."""
import argparse
import csv
import hashlib
import json
import re
import urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def strong(cj, jack):
    return cj >= 20 and cj - jack >= 5 and jack <= 0.8 * cj


def validate_public():
    panel = rows(HERE / "prism.tsv")
    eo = {r["chartkey"]: r for r in rows(HERE / "eo.tsv") if r["eo_pack"] in {"3439", "4808"}}
    native = {r["chartkey"]: r for r in rows(HERE / "ratings.tsv")}
    assert len(eo) == len(panel) == len({r["prism_note_hash"] for r in panel}) == 113
    assert {r["chartkey"] for r in panel} == set(eo)
    outcomes = Counter()
    both_strong = []
    for r in panel:
        k = r["chartkey"]
        assert (r["chart_id"], r["eo_pack"], r["eo_url"]) == (eo[k]["chart_id"], eo[k]["eo_pack"], eo[k]["url"])
        assert r["keys"] == eo[k]["keys"] == "4" and float(r["rate"]) == float(eo[k]["rate"]) == 1
        assert (r["calculator"], r["version"]) == ("etterna-515", "prismcalc-2.2@0.4.0")
        for name, field in [("cj", "Chordjack"), ("jackspeed", "JackSpeed"), ("jumpstream", "Jumpstream")]:
            assert float(r["native527_" + name]) == float(native[k][field])
        for key in ("prism_note_hash", "notes_json_sha256", "chart_json_sha256"):
            assert re.fullmatch("[0-9a-f]{64}", r[key])
        if r["note_check"] == "count_mismatch":
            assert int(r["source_notes"]) != int(r["prism_notes"]) and r["clock_span_ms"] == "NA"
            continue
        assert r["note_check"] == "verified" and r["source_notes"] == r["prism_notes"]
        assert float(r["clock_span_ms"]) <= 2.001
        nc, nj = map(float, (r["native527_cj"], r["native527_jackspeed"]))
        pc, pj = map(float, (r["prism_cj"], r["prism_jackspeed"]))
        assert nc != nj and pc != pj
        outcomes[(nc > nj, pc > pj)] += 1
        if strong(nc, nj) and strong(pc, pj):
            both_strong.append(r["chart_id"])
    assert outcomes == {(True, True): 65, (True, False): 39, (False, False): 1}
    assert both_strong == ["258773"]
    return panel, native


def read_json(url, path):
    if path is not None:
        return json.loads(path.read_bytes())
    request = urllib.request.Request(url, headers={"User-Agent": "OpenLR2-4key-validation/1"})
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.load(response)


def source_notes(file, row_index):
    import simfile
    from simfile.notes import NoteData
    from simfile.timing import TimingData
    from simfile.timing.engine import TimingEngine

    song = simfile.open(str(file))
    chart = song.charts[int(row_index)]
    assert chart.stepstype == "dance-single"
    clock = TimingEngine(TimingData(song, chart))
    notes, held = [], {}
    for n in NoteData(chart):
        if not clock.hittable(n.beat):
            continue
        t = float(clock.time_at(n.beat)) * 1000
        if n.note_type.value in ("1", "2", "4"):
            notes.append([n.column, t, t])
            if n.note_type.value != "1":
                held[n.column] = notes[-1]
        elif n.note_type.value == "3" and n.column in held:
            held.pop(n.column)[2] = t
    return sorted(notes)


def check_chart(r, meta, external, native_path, indexes):
    h = r["prism_note_hash"]
    assert meta["chartHash"] == meta["chart"]["hash"] == h
    assert meta["chart"]["keys"] == external["keys"] == 4
    assert any(x["ref"] == r["eo_pack"] and x["kind"] == "etternaPack" and x["confidence"] == "verified"
               for x in meta["sources"])
    ratings = [x for x in meta["chart"]["ratings"] if x["calculator"] == r["calculator"] and x["rate"] == 1]
    assert len(ratings) == 1 and ratings[0]["version"] == r["version"]
    for name in ("jackspeed", "jumpstream", "chordjack"):
        target = r["prism_cj"] if name == "chordjack" else r["prism_" + name]
        assert ratings[0]["skillsets"][name] == float(target)
    source = source_notes(native_path, indexes["chart_index"])
    assert hashlib.sha256(native_path.read_bytes()).hexdigest() == indexes["sha256"]
    online = sorted(external["notes"])
    assert (len(source), len(online)) == (int(r["source_notes"]), int(r["prism_notes"]))
    if r["note_check"] == "count_mismatch":
        return
    assert all(a[0] == b[0] and (a[1] == a[2]) == (b[1] == b[2]) for a,b in zip(source,online,strict=True))
    delta = [a[i] - b[i] for a,b in zip(source,online,strict=True) for i in (1,2)]
    span = max(delta) - min(delta)
    assert abs(span - float(r["clock_span_ms"])) < 1.e-6 and span <= 2.001


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, help="fetch_sources.py로 복구한 원본 상위 폴더")
    parser.add_argument("--cache", type=Path, help="실시간 API 대신 {hash}.json 및 {hash}-notes.json 읽기")
    parser.add_argument("--chart-id", type=int, help="원본 검산 범위를 단일 EO 차분으로 한정")
    args = parser.parse_args()
    panel,native = validate_public()
    if not args.sources:
        if args.cache or args.chart_id:
            parser.error("--cache 또는 --chart-id에는 --sources가 필요합니다")
        print("공개 113차분 검산 완료. 노트 일치 105, 수 차이 8. 공동 강한 조건 1.")
        return
    inventory=json.loads((HERE/"sources.json").read_bytes())["packs"]
    original={(str(pack["smo_id"]), m["sha256"]): args.sources/str(pack["smo_id"])/m["local_name"]
              for pack in inventory for m in pack["members"]}
    chosen=[r for r in panel if not args.chart_id or int(r["chart_id"])==args.chart_id]
    if not chosen:
        parser.error("차분 ID가 두 팩에 없습니다")
    for r in chosen:
        h=r["prism_note_hash"]
        url="https://prism.am/api/charts/"+h
        item=native[r["chartkey"]]
        metadata=read_json(url,args.cache/(h+".json") if args.cache else None)
        notes=read_json(url+"/notes",args.cache/(h+"-notes.json") if args.cache else None)
        check_chart(r, metadata, notes, original[(item["pack_id"],item["sha256"])], item)
    print(len(chosen),"개 차분의 공개 API와 원본 노트 검산 완료")


if __name__ == "__main__":
    main()
