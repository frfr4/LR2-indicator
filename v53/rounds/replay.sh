#!/usr/bin/env bash
# Native calculation tests. Start with an S source tree and private training inputs.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to an absolute path to an S source tree}"
T=$(cd "$(dirname "$0")" && pwd)
S="$T/../fingering"
ROOT="$T/../.."
H="$OPENLR2/LR2/chart_radar"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
W=$(mktemp -d "$PWD/v53t.XXXXXXXX")
export TMPDIR="$W"
trap 'rm -rf "$W"' EXIT
compile() { c++ -O2 -std=c++17 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
grep -q radar_v53s_11f9f99114b3356a_chart "$H/catalog.hpp"
test ! -f "$H/gauge_t.hpp"
unzip -q "$ROOT/v44/data.zip" 'samples/*.bms' -d "$W"
unzip -q "$ROOT/v47/data.zip" selection-v47.tsv -d "$W"
compile "$ROOT/v52/replay_one.cpp" -o "$W/game_s"
# Only patch a private copy. A failed comparison must leave the S source intact.
mkdir -p "$W/candidate/LR2"
cp -RL "$H" "$W/candidate/LR2/chart_radar"
git init -q "$W/candidate"
H="$W/candidate/LR2/chart_radar"
python "$T/install_t.py" "$W/candidate"
sed 's/player_s::/player_t::/g' "$S/replay_s.cpp" > "$W/replay.cpp"
compile "$W/replay.cpp" -o "$W/run"
"$W/run" rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv <universe.tsv >native_t.tsv
python "$T/catalog_t.py"
compile "$ROOT/v52/replay_one.cpp" -o "$W/game_t"
python "$T/check_native.py" "$W/game_t" "$W/game_s"
sed 's/player_s::/player_t::/g' "$S/sweep_gauge.cpp" > "$W/sweep.cpp"
compile "$W/sweep.cpp" -o "$W/gauge"
python "$T/check_controls.py" total "$W/gauge" "$W/samples"
sed 's/charts-v53s/charts-v53t/g' "$S/catalog_check.cpp" > "$W/check.cpp"
gzip -dc "$T/results/charts-v53t.tsv.gz" >"$W/charts-v53t.tsv"
compile "$W/check.cpp" -o "$W/catalog"
"$W/catalog" "$W"
mkdir "$W/cache"
compile "$H/tests/v47_runtime_check.cpp" -o "$W/check_cache"
"$W/check_cache" "$W/cache"
sed 's/S_easy/T_easy/g; s/S_hard/T_hard/g' "$S/layout_check.cpp" > "$W/layout.cpp"
compile "$W/layout.cpp" -o "$W/layout"
python "$T/check_controls.py" layout "$W/layout" "$W/samples"
