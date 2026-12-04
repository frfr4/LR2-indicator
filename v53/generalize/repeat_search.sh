#!/usr/bin/env bash
# Re-run the three archived experiments in an isolated checkout, using frozen.json.
set -euo pipefail
U=$(cd "$(dirname "$0")" && pwd)
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export U_JOBS="${U_JOBS:-3}"
W=$(mktemp -d "$PWD/u-search.XXXXXXXX")
trap 'rm -rf "$W"' EXIT
git -C "$U/../.." archive HEAD | tar -x -C "$W"
V="$W/v53/generalize"
cmp "$V/results/frozen.json" "$U/results/frozen.json"
# Never count the earlier T extension, or reuse saved predictions as new fits.
python "$V/../rounds/repartition.py"
cmp "$V/../rounds/results/partitions.tsv" "$U/../rounds/results/partitions.tsv"
for step in targets nested direct lamp_long axis_long; do
    python "$V/$step.py"
done
for file in proxy_folds.tsv nested.tsv {direct,lamp,axis}_{2000.tsv.gz,confirm.tsv,final.json} axis_{final,groups}.tsv; do
    cmp "$V/results/$file" "$U/results/$file"
done
echo 'Reproduced 18,000 original fits and their confirmation tables byte for byte.'
