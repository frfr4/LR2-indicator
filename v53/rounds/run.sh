#!/usr/bin/env bash
# One invocation for input preparation, repeated training, frozen fit and native evaluation.
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
if [[ ${1:-} != --prepared ]]; then bash "$T/prepare.sh"; fi
bash "$T/train.sh"
bash "$T/replay.sh"
python "$T/evaluate_t.py"
python "$T/unrated.py"
python "$T/decision.py"
python "$T/verify.py"
