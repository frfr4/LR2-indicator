#!/usr/bin/env bash
# Run with bash from the LR2-indicator root. Supply a disposable OpenLR2 tree at O.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to a disposable clean O installation}"
V="$PWD/v53/cadence"
T="$PWD/v53/returns"
H="$OPENLR2/LR2/chart_radar"
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
lib=${SQLITE_LIB:--lsqlite3}
build() { c++ -std=c++17 -O2 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "$lib"; }
capture() {
    local version=$1
    build v53/independent/ablate.cpp -DDIRECT_ONLY -o "$W/direct_$version"
    build v52/replay_one.cpp -o "$W/game_$version"
    build "$T/validate_o.cpp" -o "$W/replay"
    "$W/replay" < "$W/clocks" > "$W/$version.tsv"
}
python "$V/clocks.py" > "$W/clocks"
capture o
build "$V/contributions.cpp" -o "$W/old_unit"
"$W/old_unit" < "$W/clocks" > "$W/old.tsv"
build "$V/probe_p.cpp" -o "$W/probe"
"$W/probe" < "$W/clocks" > "$W/signals"
python "$V/install_p.py" "$OPENLR2"
capture p
build "$V/contributions.cpp" -DWITH_CADENCE -o "$W/new_unit"
"$W/new_unit" < "$W/clocks" > "$W/new.tsv"
unzip -q v44/data.zip 'samples/*.bms' -d "$W"
"$W/direct_p" "$W"/samples/*.bms > "$W/fixtures.tsv"
python "$V/ship.py" "$W/p.tsv" "$W/signals" "$W/fixtures.tsv"
python "$V/report_p.py" "$W/signals" "$W/o.tsv" "$W/p.tsv"
python "$V/contributions.py" "$W/old.tsv" "$W/new.tsv"
python "$V/check_p.py" "$W/direct_p"
for test in contrasts sweep embedded; do
    python "$V/$test.py" "$W/direct_o" "$W/direct_p"
done
python "$V/check_game.py" "$W/game_p" "$W/game_o"
gzip -dc "$V/results/charts-v53p.tsv.gz" > "$W/charts-v53p.tsv"
for src in "$V/span_test.cpp" "$V/catalog_check.cpp" "$T/isolation.cpp" "$T/clock_check.cpp" v53/field/gestures.cpp; do
    build "$src" -o "$W/check"
    "$W/check" "$W"
done
python "$V/archive_check.py"
