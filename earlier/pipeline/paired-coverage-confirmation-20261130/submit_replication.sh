#!/usr/bin/env bash
set -euo pipefail
umask 077
dir=${1:?remote experiment directory required}
cd "$dir"
test ! -e job-id
python3 generate.py freeze --split replication
job=$(sbatch --parsable --job-name=paired-coverage --account=__COMPLETENESS_SLURM_ACCOUNT__ --partition=gpu --qos=normal \
  --time=00:40:00 --cpus-per-task=4 --mem=24G --gres=gpu:rtx_3090:1 --array=0-11%3 \
  --output="$dir/rep-%A-%a.log" wrapper.slurm "$dir")
printf '%s\n' "$job" > job-id
printf '%s\n' "$job"
