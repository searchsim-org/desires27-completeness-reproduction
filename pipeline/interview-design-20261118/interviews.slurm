#!/usr/bin/env bash
#SBATCH --job-name=completeness-fixed-interviews
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=gpu
#SBATCH --qos=normal
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=31G
#SBATCH --time=01:00:00
#SBATCH --array=0-1%2
#SBATCH --output=__COMPLETENESS_ARCHIVE__/interview-design-20261118/interviews-%A_%a.log
set -euo pipefail
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=4
STUDY_ROOT=__COMPLETENESS_ARCHIVE__/interview-design-20261118
if [[ "$SLURM_ARRAY_TASK_ID" == 0 ]]; then STUDY_FAMILY=qwen; else STUDY_FAMILY=mistral; fi
export TRITON_CACHE_DIR="$STUDY_ROOT/cache/$STUDY_FAMILY/triton"
export TORCHINDUCTOR_CACHE_DIR="$STUDY_ROOT/cache/$STUDY_FAMILY/inductor"
export CUDA_CACHE_PATH="$STUDY_ROOT/cache/$STUDY_FAMILY/cuda"
export XDG_CACHE_HOME="$STUDY_ROOT/cache/$STUDY_FAMILY/xdg"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$CUDA_CACHE_PATH" "$XDG_CACHE_HOME"
exec __COMPLETENESS_GPU_PYTHON__ "$STUDY_ROOT/run_interviews.py" "$STUDY_FAMILY"
