#!/usr/bin/env bash
set -euo pipefail
umask 077
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4
export TRITON_CACHE_DIR="$1/cache/triton" TORCHINDUCTOR_CACHE_DIR="$1/cache/inductor"
export CUDA_CACHE_PATH="$1/cache/cuda" XDG_CACHE_HOME="$1/cache/xdg"
for family in qwen mistral; do
  __COMPLETENESS_GPU_PYTHON__ "$1/run.py" --family "$family"
done
