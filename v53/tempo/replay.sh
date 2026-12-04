#!/usr/bin/env bash
# Start from the repository root with a disposable, clean P source tree.
# The caller supplies the public archives and a private working directory.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to a clean P tree}"
: "${INPUTS:?Set INPUTS to the directory with universe.tsv, mapping.json, entries.json and observations.zip}"
Q="$PWD/v53/tempo"
V="$PWD/v53/cadence"
T="$PWD/v53/returns"
H="$OPENLR2/LR2/chart_radar"
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
build() { c++ -std=c++17 -O2 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
for f in universe.tsv mapping.json entries.json observations.zip; do cp "$INPUTS/$f" "$W/$f"; done
unzip -q v44/data.zip 'samples/*.bms' -d "$W"
unzip -q v47/data.zip selection-v47.tsv -d "$W"
python "$V/clocks.py" > "$W/clocks"
build "$T/validate_o.cpp" -o "$W/previous"
"$W/previous" < "$W/clocks" > "$W/selected.tsv"
build "$V/profile.cpp" -o "$W/profile"
python "$V/prepare_p.py" "$W/profile" "$W/refreshed.npz"
build v53/independent/ablate.cpp -DDIRECT_ONLY -o "$W/direct_p"
build v52/replay_one.cpp -o "$W/game_p"
python "$Q/install_q.py" "$OPENLR2"
build v53/independent/ablate.cpp -DDIRECT_ONLY -o "$W/direct_q"
build v52/replay_one.cpp -o "$W/game_q"
cd "$W"
for run in curve live real rich; do
    flags=()
    case "$run" in
        live) flags=(-DLIVE_TEST);;
        real) flags=(-DLIVE_TEST -DREDECODE);;
        rich) flags=(-DDEBT_TEST);;
    esac
    build "$Q/curve.cpp" "${flags[@]}" -o reader
    ./reader < clocks > "$run.tsv"
done
build "$Q/verify_curve.cpp" -o verify
./verify < curve.tsv > verified.tsv
python "$Q/source_clock.py"
python "$Q/cross_validate.py"
python "$Q/fit_gauge.py"
build "$Q/replay_g.cpp" -o lamps
./lamps rich.tsv <universe.tsv >nativeq.tsv
python "$Q/report_q.py" live.tsv verified.tsv selected.tsv refreshed.npz fit.tsv
python "$Q/gauge_report.py"
python "$Q/players_q.py"
python "$Q/paired.py" observations.zip
python "$Q/check_q.py" ./direct_q
for test in contrasts sweep embedded; do python "$Q/$test.py" ./direct_p ./direct_q; done
python "$Q/check_game.py" ./game_q ./game_p
build "$Q/sweep_gauge.cpp" -o gauge
python "$Q/gauge_controls.py" ./gauge samples
gzip -dc "$Q/results/charts-v53q.tsv.gz" > charts-v53q.tsv
build "$Q/catalog_check.cpp" -o catalog
./catalog .
mkdir cache_test
build "$H/tests/v47_runtime_check.cpp" -o cache_check
./cache_check cache_test
python "$Q/archive_check.py"
