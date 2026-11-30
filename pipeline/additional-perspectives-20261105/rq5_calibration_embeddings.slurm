#!/usr/bin/env bash
#SBATCH --job-name=completeness-cal-embeddings
#SBATCH --partition=general
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --qos=normal
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --dependency=afterok:5243345:5243398
#SBATCH --chdir=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/cal-slurm-%j.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/cal-slurm-%j.err
set -euo pipefail
__COMPLETENESS_GPU_PYTHON__ rq5_embeddings.py calibration \
  --pin embeddings/encoder-pin-v1.json \
  --split prepared/split.json \
  --plan prepared/rq5-calibration-plan.json \
  --databases rq5-calibration/qwen/generations.sqlite rq5-calibration/mistral/generations.sqlite \
  --encoder-path embeddings/encoder/e8c3b32edf5434bc2275fc9bab85f82640a19130 \
  --output embeddings/calibration-vectors-v1
