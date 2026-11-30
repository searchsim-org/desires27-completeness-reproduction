#!/usr/bin/env bash
#SBATCH --job-name=completeness-question-groups
#SBATCH --partition=general
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --qos=normal
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --chdir=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/slurm-%j.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/embeddings/slurm-%j.err
set -euo pipefail
__COMPLETENESS_GPU_PYTHON__ rq5_embeddings.py questions \
  --pin embeddings/encoder-pin-v1.json \
  --split prepared/split.json \
  --questions prepared/questions-only.jsonl \
  --encoder-path embeddings/encoder/e8c3b32edf5434bc2275fc9bab85f82640a19130 \
  --output embeddings/question-groups-v1
