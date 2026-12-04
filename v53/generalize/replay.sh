#!/usr/bin/env bash
# Run only the stand-alone native calculator tests. Never alter the S installation.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to the absolute path of a v53S source tree}"
U=$(cd "$(dirname "$0")" && pwd)
S="$U/../fingering"
ROOT="$U/../.."
H="$OPENLR2/LR2/chart_radar"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
grep -q radar_v53s_11f9f99114b3356a_chart "$H/catalog.hpp"
test ! -f "$H/gauge_t.hpp"
test ! -f "$H/gauge_u.hpp"
W=$(mktemp -d "$PWD/v53u.XXXXXXXX")
export TMPDIR="$W"
trap 'rm -rf "$W"' EXIT
compile() { c++ -O2 -std=c++17 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
unzip -q "$ROOT/v44/data.zip" 'samples/*.bms' -d "$W"
unzip -q "$ROOT/v47/data.zip" selection-v47.tsv -d "$W"
compile "$ROOT/v52/replay_one.cpp" -o "$W/game_s"
mkdir -p "$W/candidate/LR2"
cp -RL "$H" "$W/candidate/LR2/chart_radar"
git init -q "$W/candidate"
H="$W/candidate/LR2/chart_radar"
python "$U/install_u.py" "$W/candidate"
sed 's/player_s::/player_u::/g' "$S/replay_s.cpp" > "$W/replay.cpp"
compile "$W/replay.cpp" -o "$W/run"
"$W/run" rich.tsv rtrace.tsv s_hands.tsv qold.tsv sequence_s.tsv live.tsv <universe.tsv >native_u.tsv
python "$U/catalog_u.py"
compile "$ROOT/v52/replay_one.cpp" -o "$W/game_u"
python "$U/check_u.py" catalog "$W/game_u" "$W/game_s"
sed 's/player_s::/player_u::/g' "$S/sweep_gauge.cpp" > "$W/sweep.cpp"
compile "$W/sweep.cpp" -o "$W/gauge"
python "$U/check_u.py" total "$W/gauge" "$W/samples"
sed 's/charts-v53s/charts-v53u/g' "$S/catalog_check.cpp" > "$W/check.cpp"
gzip -dc "$U/results/charts-v53u.tsv.gz" > "$W/charts-v53u.tsv"
compile "$W/check.cpp" -o "$W/catalog"
"$W/catalog" "$W"
mkdir "$W/cache"
compile "$H/tests/v47_runtime_check.cpp" -o "$W/check_cache"
"$W/check_cache" "$W/cache"
sed 's/S_easy/U_easy/g; s/S_hard/U_hard/g' "$S/layout_check.cpp" > "$W/layout.cpp"
compile "$W/layout.cpp" -o "$W/layout"
python "$U/check_u.py" layout "$W/layout" "$W/samples"
