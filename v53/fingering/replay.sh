#!/usr/bin/env bash
# From a disposable repository copy. The input OpenLR2 tree is upgraded from R to S.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to an absolute path to a disposable R source tree}"
: "${INPUTS:?Set INPUTS to the directory containing the four verified inputs}"
ROOT="$PWD"
V="$ROOT/v53/cadence"
Q="$ROOT/v53/tempo"
Z="$ROOT/v53/balance"
S="$ROOT/v53/fingering"
H="$OPENLR2/LR2/chart_radar"
grep -q 'radar_v53r_5f6d3f83902870fa_chart' "$H/catalog.hpp"
test ! -f "$H/gauge_s.hpp"
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
compile() { c++ -std=c++17 -O2 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
for f in universe.tsv mapping.json entries.json observations.zip; do cp "$INPUTS/$f" "$W/$f"; done
unzip -q v44/data.zip 'samples/*.bms' -d "$W"
unzip -q v47/data.zip selection-v47.tsv -d "$W"
python "$V/clocks.py" > "$W/clocks"
cd "$W"
compile "$ROOT/v52/replay_one.cpp" -o game_r
extract() {
    local target=$1
    shift
    compile "$@" -o reader
    ./reader <clocks >"$target.tsv"
}
extract live "$Q/curve.cpp" -DLIVE_TEST
extract rich "$Q/curve.cpp" -DDEBT_TEST
extract rtrace "$Z/trace.cpp"
extract s_hands "$S/hands.cpp"
extract sequence_s "$S/sequence.cpp"
extract s_keys "$S/keyboard.cpp"
extract s_geometry "$S/geometry.cpp"
compile "$S/hands.cpp" -DRESERVE -o reserve
./reserve <clocks >s_reserve.tsv 2>s_panel.txt
python "$Z/table_r.py" --prepare
for stage in training players_fit search refine select_s mixture verify_choices radar_s shape fit_s; do
    python "$S/$stage.py"
done
python "$S/install_s.py" "$OPENLR2"
compile "$S/replay_s.cpp" -o run_s
./run_s rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv <universe.tsv >native_s.tsv
for stage in catalog report_s player_eval pairs_s; do python "$S/$stage.py"; done
compile "$ROOT/v52/replay_one.cpp" -o game_s
python "$S/check_game.py" ./game_s ./game_r
compile "$S/layout_check.cpp" -o layout_s
python "$S/layout_controls.py" ./layout_s samples
compile "$S/sweep_gauge.cpp" -o totals_s
python "$S/gauge_controls.py" ./totals_s samples
gzip -dc "$S/results/charts-v53s.tsv.gz" >charts-v53s.tsv
compile "$S/catalog_check.cpp" -o catalog_s
./catalog_s .
mkdir cache_test
compile "$H/tests/v47_runtime_check.cpp" -o cache_check
./cache_check cache_test
python "$S/archive_check.py"
