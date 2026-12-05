#!/bin/bash
#SBATCH --job-name=completeness-exact-reuse
#SBATCH --account=__COMPLETENESS_SLURM_ACCOUNT__
#SBATCH --partition=general
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:15:00
#SBATCH --output=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/standard-generation/logs/exact-reuse-%j.out
#SBATCH --error=__COMPLETENESS_ARCHIVE__/full-rq-execution-20261105-v1/standard-generation/logs/exact-reuse-%j.err
set -euo pipefail
root=__COMPLETENESS_ARCHIVE__
exec __COMPLETENESS_GPU_PYTHON__ "$root/full-rq-execution-20261105-v1/code/audit_generation_duplicates.py" \
  --qwen "$root/society-pilot-qwen-retry-20261013-01/qwen/events.jsonl" \
  --mistral "$root/society-pilot-20261010-01/mistral/events.jsonl" \
  --output "$root/full-rq-execution-20261105-v1/accounting/development-exact-output-reuse.json"
