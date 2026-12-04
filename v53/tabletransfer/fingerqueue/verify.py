"""원본 없이 학습 대장과 보호 평가, 재타 연구의 고정 지문을 검산한다."""
import csv
import hashlib
import json
from pathlib import Path
from runpy import run_path

HERE=Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    training=json.loads((HERE/"training.json").read_text())
    with (HERE/"settings.tsv").open() as stream:
        ledger=list(csv.DictReader(stream,delimiter="\t"))
    assert len(ledger)==len({(x["arm"],x["id"]) for x in ledger})==training["distinct_specs"]==80
    assert digest(HERE/"settings.tsv")==training["settings_sha256"]
    assert [training[k] for k in ("select_fits","confirm_fits","final_fits")]==[640,16,2]
    assert training["fresh_fit_count"]==658 and training["cpp_raw_cells"]==5670
    result=json.loads((HERE/"validation/result.json").read_bytes())
    assert result["receipt"]["fingerqueue-20261204/predictions.tsv"]==training["predictions"]
    radar=HERE.parent/"radarlearn/jackroles/recovery"
    recovery=json.loads((radar/"results.json").read_bytes())
    assert recovery["spec_sha256"]==digest(radar/"protocol.md")
    assert recovery["axis_fits"]==90 and recovery["diagnostic_axis_fits"]==3
    run_path(str(HERE/"validation/verify.py"),run_name="__main__")
    print("난도 80설정·658회 적합, 레이더 6설정·90회 적합과 추가 진단 3회")


if __name__=="__main__":
    verify()
