#!/usr/bin/env bash
#SBATCH --job-name=completeness-rq5-calibration
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=gpu
#SBATCH --qos=normal
#SBATCH --gres=gpu:l40s:1
#SBATCH --cpus-per-task=4
#SBATCH --mem=31G
#SBATCH --time=02:00:00
#SBATCH --array=0-1%2
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/logs/rq5-calibration-%A_%a.out
set -euo pipefail
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export TOKENIZERS_PARALLELISM=false
export OMP_NUM_THREADS=4
RQ_ROOT=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1
if [[ "$SLURM_ARRAY_TASK_ID" == 0 ]]; then
    FAMILY=qwen
    MODEL_ID=Qwen/Qwen2.5-7B-Instruct
    REVISION=a09a35458c702b33eeacc393d103063234e8bc28
    SNAPSHOT=__COMPLETENESS_MODEL_CACHE__/models--Qwen--Qwen2.5-7B-Instruct/snapshots/$REVISION
else
    FAMILY=mistral
    MODEL_ID=mistralai/Mistral-7B-Instruct-v0.3
    REVISION=c170c708c41dac9275d15a8fff4eca08d52bab71
    SNAPSHOT=__COMPLETENESS_MODEL_CACHE__/models--mistralai--Mistral-7B-Instruct-v0.3/snapshots/$REVISION
fi
RQ_CACHE_ROOT="$RQ_ROOT/cache/rq5-calibration/$FAMILY"
export TRITON_CACHE_DIR="$RQ_CACHE_ROOT/triton"
export TORCHINDUCTOR_CACHE_DIR="$RQ_CACHE_ROOT/inductor"
export CUDA_CACHE_PATH="$RQ_CACHE_ROOT/cuda"
export TORCH_HOME="$RQ_CACHE_ROOT/torch"
export HF_XET_CACHE="$RQ_CACHE_ROOT/xet"
export XDG_CACHE_HOME="$RQ_CACHE_ROOT/xdg"
mkdir -p "$TRITON_CACHE_DIR" "$TORCHINDUCTOR_CACHE_DIR" "$CUDA_CACHE_PATH" "$TORCH_HOME" "$HF_XET_CACHE" "$XDG_CACHE_HOME"
exec __COMPLETENESS_GPU_PYTHON__ "$RQ_ROOT/code/rq5_generate.py" \
    --plan "$RQ_ROOT/prepared/rq5-calibration-plan.json" \
    --questions "$RQ_ROOT/prepared/questions-only.jsonl" \
    --model "$SNAPSHOT" --model-id "$MODEL_ID" --revision "$REVISION" \
    --protocol "$RQ_ROOT/code/society_protocol.py" \
    --family "$FAMILY" --output "$RQ_ROOT/rq5-calibration/$FAMILY"
