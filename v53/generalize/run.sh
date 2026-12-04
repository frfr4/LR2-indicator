#!/usr/bin/env bash
# Execute from the private calculation directory, with OPENLR2 pointing to a clean S tree.
set -euo pipefail
U=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
: "${OPENLR2:?Set OPENLR2 to the absolute path of a v53S source tree}"
python -S "$U/audit_u.py"
case "${1:-}" in
  '') bash "$U/../rounds/prepare.sh" ;;
  --prepared) test -s s_inputs.npz ;;
  *) echo "Usage: bash run.sh [--prepared]" >&2; exit 2 ;;
esac
if [[ ${REPEAT_SEARCH:-0} == 1 ]]; then bash "$U/repeat_search.sh"; fi
python "$U/export_u.py"
bash "$U/replay.sh"
python "$U/evaluate_u.py"
python "$U/evidence_u.py"
python -S "$U/coverage_u.py"
python -S "$U/verify_u.py"
