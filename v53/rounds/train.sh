#!/usr/bin/env bash
# Run in the directory of S training inputs. Rebuild alternative splits before confirming.
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
for source in s_inputs.npz s_aux_{-1,0,1,2,3,4}.npz entries.json observations.zip; do test -s "$source"; done
python "$T/repartition.py"
python "$T/axes.py"
python "$T/batch.py" --rounds "${T_ROUNDS:-16}"
python "$T/paired_rounds.py"
python "$T/export_t.py"
