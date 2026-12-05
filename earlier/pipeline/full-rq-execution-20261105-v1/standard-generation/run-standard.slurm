#!/usr/bin/env bash
#SBATCH --job-name=completeness-rq234
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=gpu
#SBATCH --qos=normal
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=31G
#SBATCH --time=12:00:00
#SBATCH --array=0-21%2
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/standard-generation/logs/%x-%A_%a.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/standard-generation/logs/%x-%A_%a.err
set -euo pipefail
: "${SLURM_JOB_ID:?Submit through Slurm}"
: "${SLURM_ARRAY_TASK_ID:?Submit the fixed 22-task array}"
run_dir="${1:?Absolute run root required}"
clearance_receipt="${2:?Separately supplied natural matching clearance receipt required}"
shift 2
case "$run_dir" in __COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1) ;; *) exit 2 ;; esac
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 PYTHONUNBUFFERED=1
export TRITON_CACHE_DIR="$run_dir/standard-generation/cache/triton-$SLURM_ARRAY_TASK_ID"
export TORCHINDUCTOR_CACHE_DIR="$run_dir/standard-generation/cache/inductor-$SLURM_ARRAY_TASK_ID"
export CUDA_CACHE_PATH="$run_dir/standard-generation/cache/cuda-$SLURM_ARRAY_TASK_ID"
export TORCH_HOME="$run_dir/standard-generation/cache/torch-$SLURM_ARRAY_TASK_ID"
export XDG_CACHE_HOME="$run_dir/standard-generation/cache/xdg-$SLURM_ARRAY_TASK_ID"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$CUDA_CACHE_PATH" "$TORCH_HOME" "$XDG_CACHE_HOME"
cd "$run_dir/standard-generation"
srun __COMPLETENESS_GPU_PYTHON__ run_task.py \
  --run-root "$run_dir" --task-index "$SLURM_ARRAY_TASK_ID" \
  --clearance-receipt "$clearance_receipt" "$@"
