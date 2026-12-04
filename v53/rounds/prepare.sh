#!/usr/bin/env bash
# Reconstruct private model inputs in the working directory, with S already installed.
set -euo pipefail
: "${OPENLR2:?Set OPENLR2 to an absolute path to a disposable S source tree}"
T=$(cd "$(dirname "$0")" && pwd)
V="$T/../cadence"
Q="$T/../tempo"
Z="$T/../balance"
S="$T/../fingering"
H="$OPENLR2/LR2/chart_radar"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
grep -q radar_v53s_11f9f99114b3356a_chart "$H/catalog.hpp"
test ! -f "$H/gauge_t.hpp"
for f in universe.tsv entries.json observations.zip mapping.json; do test -s "$f"; done
W=$(mktemp -d "$PWD/v53t.XXXXXXXX")
export TMPDIR="$W"
trap 'rm -rf "$W"' EXIT
compile() { c++ -std=c++17 -O2 -I"$H" -I"$OPENLR2/dep/sqlite" "$@" "${SQLITE_LIB:--lsqlite3}"; }
python "$V/clocks.py" >clocks
extract() {
    local target=$1
    shift
    compile "$@" -o "$W/read"
    "$W/read" <clocks >"$target.tsv"
}
# Only the reference speed sweep is cached. The file contains six
# pre-rounding measurements per public chart and no underlying events.
if [[ ${RECOMPUTE_SPEED:-0} == 1 ]]; then
    extract live "$Q/curve.cpp" -DLIVE_TEST
else
    python - "$T/results/speed_input.tsv.gz" <<'PYTHON'
import sys,gzip,hashlib
from pathlib import Path
assert hashlib.sha256(Path('clocks').read_bytes()).hexdigest()=='848c728013b5b0f68ad28441b5f2fd6fec9ed45def059985c06bcec74b8670a7', 'Different clocks, set RECOMPUTE_SPEED=1'
data=gzip.decompress(Path(sys.argv[1]).read_bytes())
assert hashlib.sha256(data).hexdigest()=='6619ef45e0bc4dd24bb48f5ba83e52089473655ab18ccac70131ee5c632354ad'
Path('live.tsv').write_bytes(data)
PYTHON
fi
extract rich "$Q/curve.cpp" -DDEBT_TEST
extract rtrace "$Z/trace.cpp"
# Use the installed copies of the headers in both probes.
cp "$S/hands.cpp" "$S/sequence.cpp" "$W/"
extract s_hands "$W/hands.cpp"
extract sequence_s "$W/sequence.cpp"
python "$Z/table_r.py" --prepare
python "$S/training.py"
PYTHONPATH="$S" python - <<'PY'
from pathlib import Path
import players_fit,training
training.OUT=Path.cwd()
players_fit.main()
PY
