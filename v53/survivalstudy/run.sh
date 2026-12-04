#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
prepared=$(realpath "${1:?rounds/prepare.sh 결과 및 native_s.tsv 폴더}")
run=$(realpath -m "${2:?비공개 중간 폴더}")
samples=$(realpath "${3:?원본 회귀용 BMS 6개 폴더}")
openlr=$(realpath "${OPENLR2:?S 적용 OpenLR2 소스 폴더}")
for dir in "$prepared" "$run" "$samples"; do
    case "$dir/" in "$repo/"*) echo "비공개 입력과 계산 파일은 저장소 밖에 두세요." >&2; exit 2 ;; esac
done
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
mkdir -p "$run"
exec 8>"$run/.driver.lock"
flock 8
header="$openlr/LR2/chart_radar"
grep -q radar_v53s_11f9f99114b3356a_chart "$header/catalog.hpp"
(cd "$prepared" && echo '848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7  clocks' | sha256sum -c -)
key=$(
    {
        c++ --version
        sha256sum "$header/hands_s.hpp" "$header/gauge_reference.hpp" "$here/../endingstudy/ending.hpp" "$here/survival.hpp" "$here/replay.cpp" "$here/search.py" "$here/baseline.py" "$here/neutral/train.py" "$here/neutral/extract.cpp" "$prepared/clocks" "$prepared/native_s.tsv" "$prepared/s_inputs.npz"
    } | sha256sum | cut -d' ' -f1
)
stage="$run/$key"
mkdir -p "$stage"
if ! (cd "$stage" && test -s clocks.sha256 && sha256sum --status -c clocks.sha256); then
    c++ -O2 -std=c++17 -I"$header" "$here/replay.cpp" -o "$stage/extract"
    "$stage/extract" < "$prepared/clocks" > "$stage/clock-output.part"
    test "$(wc -l < "$stage/clock-output.part")" -eq 2835
    mv "$stage/clock-output.part" "$stage/timeline.tsv"
    (cd "$stage" && sha256sum timeline.tsv > clocks.sha256)
fi
python "$here/baseline.py" "$prepared" "$stage"
python "$here/search.py" "$prepared" "$stage" "$stage/results"
python "$here/development.py" "$prepared" "$stage" "$stage/results"
if test -s "$stage/candidate.tsv"; then
    c++ -O2 -std=c++17 -I"$header" -I"$openlr/dep/sqlite" "$here/native.cpp" "${SQLITE_LIB:--lsqlite3}" -o "$stage/native"
    python "$here/check.py" "$prepared" "$stage" "$samples" "$stage/native" "$stage/results"
fi
echo "$stage/results"
