#!/usr/bin/env bash
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=gpu
#SBATCH --qos=normal
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=31G
#SBATCH --time=02:00:00
set -euo pipefail
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=4
CONFIRM_BASE=__COMPLETENESS_ARCHIVE__/interview-design-20261118
CONFIRM_MODE="$1"
CONFIRM_STAGE="$2"
CONFIRM_FAMILY="$3"
export TRITON_CACHE_DIR="$CONFIRM_BASE/cache/$CONFIRM_FAMILY/triton"
export TORCHINDUCTOR_CACHE_DIR="$CONFIRM_BASE/cache/$CONFIRM_FAMILY/inductor"
export CUDA_CACHE_PATH="$CONFIRM_BASE/cache/$CONFIRM_FAMILY/cuda"
export XDG_CACHE_HOME="$CONFIRM_BASE/cache/$CONFIRM_FAMILY/xdg"
if [[ "$CONFIRM_MODE" == "confirmation" ]]; then
  CONFIRM_SHARD="${SLURM_ARRAY_TASK_ID:?Confirmation needs its frozen question shard}"
  exec __COMPLETENESS_GPU_PYTHON__ "$CONFIRM_BASE/parallel-rq-code-v1/confirm_runner.py" "$CONFIRM_MODE" "$CONFIRM_STAGE" "$CONFIRM_FAMILY" --shard "$CONFIRM_SHARD"
fi
exec __COMPLETENESS_GPU_PYTHON__ "$CONFIRM_BASE/parallel-rq-code-v1/confirm_runner.py" "$CONFIRM_MODE" "$CONFIRM_STAGE" "$CONFIRM_FAMILY"
