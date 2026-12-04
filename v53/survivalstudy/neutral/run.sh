#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
prepared=$(realpath "${1:?준비한 비공개 폴더}")
first=$(realpath "${2:?1차 실험 결과 폴더}")
samples=$(realpath "${3:?6개 고정 원본 BMS 폴더}")
src=$(realpath "${OPENLR2:?S 적용 원본}")
repo=$(cd "$here/../../.." && pwd)
case "$first/" in "$repo/"*) echo "저장소 밖의 작업 폴더가 필요합니다" >&2; exit 2 ;; esac
work="$first/neutral"
mkdir -p "$work/results"
exec 9>"$work/.driver.lock"
flock 9
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
header="$src/LR2/chart_radar"
echo '중립 생존 비용 세 배속 재생'
echo "848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7  $prepared/clocks" | sha256sum -c -
key=$(
    { c++ --version; sha256sum "$prepared/clocks" "$header/hands_s.hpp" "$here/../../endingstudy/ending.hpp" "$here/extract.cpp" "$here/../survival.hpp"; } | sha256sum | cut -d' ' -f1
)
if ! (cd "$work" && test -s "speed-$key.sha256" && sha256sum --status -c "speed-$key.sha256"); then
    c++ -std=c++17 -O2 -I"$header" "$here/extract.cpp" -o "$work/extract"
    for rate in 1 .98 1.02; do
        "$work/extract" "$rate" < "$prepared/clocks" > "$work/$rate.part"
        test "$(wc -l < "$work/$rate.part")" -eq 2835
        mv "$work/$rate.part" "$work/$rate.tsv"
    done
    (cd "$work" && sha256sum 1.tsv .98.tsv 1.02.tsv > "speed-$key.sha256")
fi
python "$here/train.py" "$prepared" "$first" "$work/results"
python "$here/../development.py" "$prepared" "$work" "$work/results"
c++ -std=c++17 -O2 -DNEUTRAL_HARD -I"$header" -I"$src/dep/sqlite" "$here/../native.cpp" "${SQLITE_LIB:--lsqlite3}" -o "$work/native"
python "$here/../check.py" --neutral "$prepared" "$work" "$samples" "$work/native" "$work/results"
python "$here/speed.py" "$prepared" "$work" "$work/native" "$prepared/live.tsv" "$work/results"
echo "$work/results"
