#!/usr/bin/env bash
set -euo pipefail
umask 077
dir=${1:?remote experiment directory required}
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=8
__COMPLETENESS_GPU_PYTHON__ -u "$dir/verify_live.py" > "$dir/verified-aggregate.pending"
mv "$dir/verified-aggregate.pending" "$dir/verified-aggregate.json"
