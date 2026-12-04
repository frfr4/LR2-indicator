#!/usr/bin/env bash
# Run from the repository root. The disposable Q source becomes R.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to a clean Q source tree}"
: "${INPUTS:?Set INPUTS to the directory with the four verified inputs}"
Q="$PWD/v53/tempo"
V="$PWD/v53/cadence"
Z="$PWD/v53/balance"
H="$OPENLR2/LR2/chart_radar"
ROOT="$PWD"
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
compile() { c++ -std=c++17 -O2 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
for f in universe.tsv mapping.json entries.json observations.zip; do cp "$INPUTS/$f" "$W/$f"; done
unzip -q v44/data.zip 'samples/*.bms' -d "$W"
unzip -q v47/data.zip selection-v47.tsv -d "$W"
python "$V/clocks.py" > "$W/clocks"
cd "$W"
compile "$ROOT/v53/independent/ablate.cpp" -DDIRECT_ONLY -o direct_q
compile "$ROOT/v52/replay_one.cpp" -o game_q
for run in curve live real rich; do
    flags=()
    case "$run" in
        live) flags=(-DLIVE_TEST);;
        real) flags=(-DLIVE_TEST -DREDECODE);;
        rich) flags=(-DDEBT_TEST);;
    esac
    compile "$Q/curve.cpp" "${flags[@]}" -o reader
    ./reader <clocks >"$run.tsv"
done
compile -I"$Z" "$Z/trace.cpp" -o trace
./trace <clocks >rtrace.tsv
python "$Z/fit_r.py" --folds
python "$Z/axis_r.py"
python "$Z/install_r.py" "$OPENLR2"
compile "$ROOT/v53/independent/ablate.cpp" -DDIRECT_ONLY -o direct_r
compile "$ROOT/v52/replay_one.cpp" -o game_r
compile "$Z/verify_curve.cpp" -o verify
./verify <curve.tsv >verifiedR.tsv
python "$Z/table_r.py" --prepare
compile "$Z/replay_r.cpp" -o runr
./runr rich.tsv rtrace.tsv live.tsv qold.tsv <universe.tsv >nativeR.tsv
python "$Z/table_r.py"
python "$Z/report_r.py"
python "$Z/validation.py"
python "$Z/players_r.py"
python "$Z/check_r.py" ./direct_r
for test in contrasts sweep embedded movement; do python "$Z/$test.py" ./direct_q ./direct_r; done
python "$Z/check_game.py" ./game_r ./game_q
compile "$Z/sweep_gauge.cpp" -o gauge
python "$Z/gauge_controls.py" ./gauge samples
gzip -dc "$Z/results/charts-v53r.tsv.gz" >charts-v53r.tsv
compile "$Z/catalog_check.cpp" -o catalog
./catalog .
mkdir cache_test
compile "$H/tests/v47_runtime_check.cpp" -o cache_check
./cache_check cache_test
python "$Z/archive_check.py"
