#!/usr/bin/env bash
set -euo pipefail
umask 077
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4
cache="$(dirname "$1")/cache/qwen"
export TRITON_CACHE_DIR="$cache/triton" TORCHINDUCTOR_CACHE_DIR="$cache/inductor"
export CUDA_CACHE_PATH="$cache/cuda" XDG_CACHE_HOME="$cache/xdg"
exec __COMPLETENESS_GPU_PYTHON__ "$1/run.py" --shard "$SLURM_ARRAY_TASK_ID"
