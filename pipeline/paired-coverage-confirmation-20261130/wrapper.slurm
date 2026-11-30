#!/usr/bin/env bash
set -euo pipefail
umask 077
dir=${1:?remote experiment directory required}
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4
export TRITON_CACHE_DIR="$dir/cache/triton" TORCHINDUCTOR_CACHE_DIR="$dir/cache/inductor"
export CUDA_CACHE_PATH="$dir/cache/cuda" XDG_CACHE_HOME="$dir/cache/xdg"
exec __COMPLETENESS_GPU_PYTHON__ -u "$dir/generate.py" generate --shard "${SLURM_ARRAY_TASK_ID:?}"
