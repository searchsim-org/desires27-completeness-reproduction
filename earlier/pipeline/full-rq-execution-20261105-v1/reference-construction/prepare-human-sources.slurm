#!/usr/bin/env bash
#SBATCH --job-name=completeness-human-source55
#SBATCH --partition=general
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --qos=normal
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --chdir=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/reference-construction
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/reference-construction/logs/prepare-%j.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/reference-construction/logs/prepare-%j.err
set -euo pipefail
REF_ROOT=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/reference-construction
export XDG_CACHE_HOME="$REF_ROOT/cache/xdg"
mkdir -p "$XDG_CACHE_HOME"
__COMPLETENESS_GPU_PYTHON__ code/prepare_human_sources.py \
 --root "$REF_ROOT" \
 --source __COMPLETENESS_ARCHIVE__/audit-20261009-01/data/prolific_with_clusters_kmeans_merged_public.parquet \
 --questions ../prepared/questions-only.jsonl --split ../prepared/split.json \
 --protocol protocol-v1.json --protocol-sha256 703e7d6e077ce7e0ec12465732eb2d9cf10aa00de00897527a13e29dc44ad255 \
 --old-catalogues __COMPLETENESS_ARCHIVE__/additional-perspectives-20261105-01/subscription-full/human-catalogue-reviewed \
 --output "$REF_ROOT/prepared"
