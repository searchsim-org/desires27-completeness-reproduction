#!/usr/bin/env bash
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=gpu
#SBATCH --qos=normal
#SBATCH --gres=gpu:rtx_3090:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=31G
#SBATCH --time=02:00:00
set -euo pipefail
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4
STUDY_BASE=__COMPLETENESS_ARCHIVE__/interview-design-20261118
export TRITON_CACHE_DIR="$STUDY_BASE/cache/$2/triton"
export TORCHINDUCTOR_CACHE_DIR="$STUDY_BASE/cache/$2/inductor"
export CUDA_CACHE_PATH="$STUDY_BASE/cache/$2/cuda"
export XDG_CACHE_HOME="$STUDY_BASE/cache/$2/xdg"
exec __COMPLETENESS_GPU_PYTHON__ "$STUDY_BASE/five-milestones-code/run_replay_identity.py" "$1" "$2"
