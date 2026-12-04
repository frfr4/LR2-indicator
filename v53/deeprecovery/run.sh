#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${OPENLR2:?v53S 설치 경로가 필요합니다}"
prepared=$(realpath "${1:?rounds/prepare.sh 완료 경로}")
out=$(realpath -m "${2:?비공개 저장 경로}")
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
for item in "$prepared" "$out"; do
    case "$item/" in "$repo/"*) echo "비공개 입력과 결과는 저장소 밖에 둡니다." >&2; exit 2 ;; esac
done
mkdir -p "$out"
exec 8>"$out/.driver.lock"
flock 8
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
cd "$prepared"
echo '848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7  clocks' | sha256sum -c -
echo '58bdf42ad93cc6d6693f59725837d4ce33d728a52d5643ed30998681f4e0b313  universe.tsv' | sha256sum -c -
h="$OPENLR2/LR2/chart_radar"
grep -q radar_v53s_11f9f99114b3356a_chart "$h/catalog.hpp"
# Source and compiler changes get a separate native cache.
key=$({ c++ --version; sha256sum "$here/exposure.cpp" "$here/../endingstudy/ending.hpp" "$h/hands_s.hpp" "$h/gauge_reference.hpp"; } | sha256sum | cut -d' ' -f1)
native="$out/native/$key"
mkdir -p "$native"
if ! (cd "$native" && test -f reference.sha256 && sha256sum --status -c reference.sha256); then
    c++ -O2 -std=c++17 -I"$h" "$here/exposure.cpp" -o "$native/read"
    "$native/read" <clocks > "$native/exposure.part"
    test "$(wc -l < "$native/exposure.part")" -eq 2835
    mv "$native/exposure.part" "$native/exposure.tsv"
    (cd "$native" && sha256sum exposure.tsv >reference.sha256)
fi
if test -e "$out/exposure.tsv" && ! cmp -s "$out/exposure.tsv" "$native/exposure.tsv"; then
    echo "기존 측정이 다릅니다. 별도 출력 폴더에서 새 실험을 실행하세요." >&2; exit 2
fi
if ! test -e "$out/exposure.tsv"; then ln "$native/exposure.tsv" "$out/exposure.tsv"; fi
# S chart features and the raw R/S comparator come from the same original replay.
if ! test -s native_s.tsv; then
    c++ -std=c++17 -O2 -I"$h" -I"$OPENLR2/dep/sqlite" "$here/../fingering/replay_s.cpp" "${SQLITE_LIB:--lsqlite3}" -o "$native/s_reference"
    "$native/s_reference" rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv <universe.tsv >"$native/native_s.part"
    test "$(wc -l < "$native/native_s.part")" -eq 2835
    mv "$native/native_s.part" "$native/native_s.tsv"
    ln "$native/native_s.tsv" native_s.tsv
fi
python "$here/campaign.py" "$out"
python "$here/verify_native.py" "$out"
python "$here/diagnose.py" "$out"
python "$here/exact.py" "$out"
python "$here/verify_native.py" "$out/exact"
python "$here/resume_check.py" "$out"
python "$here/isolation.py" "$out"
python "$here/manifest.py" "$out"
