#!/usr/bin/env bash
# 준비된 원자료와 계산 결과를 공개 저장소 밖에 둔다.
set -euo pipefail
umask 077
: "${OPENLR2:?S 설치 경로가 필요합니다}"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
prepared=$(realpath "${1:?rounds/prepare.sh 결과 폴더}")
out=$(realpath -m "${2:?비공개 계산·체크포인트 폴더}")
for path in "$prepared" "$out"; do
    case "$path/" in "$repo/"*) echo "저장소 밖의 비공개 경로를 지정하세요." >&2; exit 2 ;; esac
done
mkdir -p "$out"
exec 9>"$out/.run.lock"
flock 9
cd "$prepared"
export PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
h="$OPENLR2/LR2/chart_radar"
grep -q radar_v53s_11f9f99114b3356a_chart "$h/catalog.hpp"
echo '848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7  clocks' | sha256sum -c -
echo '58bdf42ad93cc6d6693f59725837d4ce33d728a52d5643ed30998681f4e0b313  universe.tsv' | sha256sum -c -
# 버전이 바뀌면 이전 결과를 보존한 채 새 계산 디렉터리를 열고,
# 같은 버전은 체크섬이 온전한 경우에만 다시 쓴다.
key=$(
    {
        c++ --version
        sha256sum "$h"/*.hpp "$here/replay.cpp" "$here/ending.hpp" "$here/native_recovery.cpp" "$here/check_native.py" "$here/run.sh" "$here/study.py" "$here/recovery_cv.py" \
            "$here/recovery_pairs.py" "$here/../fingering/replay_s.cpp" "$OPENLR2/dep/sqlite/sqlite3.h" \
            rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv
    } | sha256sum | cut -d' ' -f1
)
work="$out/$key"
mkdir -p "$work"
if ! (cd "$work" && test -f native.sha256 && sha256sum --status -c native.sha256); then
    c++ -std=c++17 -O2 -I"$h" "$here/replay.cpp" -o "$work/replay"
    "$work/replay" < clocks > "$work/ending.part"
    c++ -std=c++17 -O2 -I"$h" -I"$OPENLR2/dep/sqlite" "$here/../fingering/replay_s.cpp" "${SQLITE_LIB:--lsqlite3}" -o "$work/replay_s"
    "$work/replay_s" rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv < universe.tsv > "$work/native_s.part"
    for file in ending native_s; do
        test "$(wc -l < "$work/$file.part")" -eq 2835
        mv "$work/$file.part" "$work/$file.tsv"
    done
    (cd "$work" && sha256sum ending.tsv native_s.tsv > native.sha256)
fi
python "$here/study.py" "$work/ending.tsv" "$work/native_s.tsv" "$work/eval"
python "$here/recovery_pairs.py" "$work/ending.tsv" "$work/eval"
python "$here/recovery_cv.py" "$work/ending.tsv" "$work/eval"
c++ -std=c++17 -O2 -I"$h" -I"$OPENLR2/dep/sqlite" "$here/native_recovery.cpp" "${SQLITE_LIB:--lsqlite3}" -o "$work/native_recovery"
python "$here/check_native.py" "$work/ending.tsv" "$work/eval" "$work/native_recovery"
echo "연구 결과 $work/eval"
