#!/usr/bin/env bash
#SBATCH --job-name=completeness-cal-embeddings
#SBATCH --partition=general
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --qos=normal
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --dependency=afterok:5243907:5243909
#SBATCH --chdir=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/cal-slurm-%j.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/cal-slurm-%j.err
set -euo pipefail
RQ_ROOT=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1
export XDG_CACHE_HOME="$RQ_ROOT/cache/xdg"
export HF_HOME="$RQ_ROOT/cache/huggingface"
export HF_HUB_CACHE="$RQ_ROOT/cache/huggingface/hub"
export HF_XET_CACHE="$RQ_ROOT/cache/huggingface/xet"
export TRITON_CACHE_DIR="$RQ_ROOT/cache/triton"
export TORCHINDUCTOR_CACHE_DIR="$RQ_ROOT/cache/torchinductor"
export CUDA_CACHE_PATH="$RQ_ROOT/cache/cuda"
export TORCH_HOME="$RQ_ROOT/cache/torch"
mkdir -p "$XDG_CACHE_HOME" "$HF_HOME" "$HF_HUB_CACHE" "$HF_XET_CACHE" "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$CUDA_CACHE_PATH" "$TORCH_HOME"
__COMPLETENESS_GPU_PYTHON__ rq5_embeddings.py calibration \
  --pin embeddings/encoder-pin-v1.json \
  --split prepared/split.json \
  --plan prepared/rq5-calibration-plan.json \
  --databases rq5-calibration/qwen/generations.sqlite rq5-calibration/mistral/generations.sqlite \
  --encoder-path embeddings/encoder/e8c3b32edf5434bc2275fc9bab85f82640a19130 \
  --output embeddings/calibration-vectors-v1
