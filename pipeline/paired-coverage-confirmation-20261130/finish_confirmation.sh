#!/usr/bin/env bash
set -euo pipefail

base=__COMPLETENESS_ARCHIVE__/interview-design-20261118
dev="$base/paired-coverage-development-20261130-v1"
confirmation="$base/paired-coverage-confirmation-20261130-v1"
audit="$base/paired-coverage-confirm-audit-20261130-v1"
artifacts=paper-notes/completeness-fast-track-20261127
runner=experiments/matched-start-20261127/score_run.py

remote() {
    ssh -o BatchMode=yes -o ServerAliveInterval=10 -o ServerAliveCountMax=2 __COMPLETENESS_SSH_HOST__ "$1"
}

wait_for_job() {
    local job state
    job=${1%%;*}
    [[ "$job" =~ ^[0-9]+$ ]]
    while true; do
        state=$(remote "sacct -n -X -j '$job' -o State -P")
        case "$state" in
            *FAILED*|*CANCELLED*|*TIMEOUT*|*OUT_OF_MEMORY*|*NODE_FAIL*|*BOOT_FAIL*)
                printf 'Slurm job %s stopped with %s\n' "$job" "$state" >&2
                return 1
                ;;
            COMPLETED) return 0 ;;
        esac
        sleep 20
    done
}

copy_aggregate() {
    local source="$1" local_output="$2"
    remote "cat '$source'" > "$local_output.pending"
    python3 -m json.tool "$local_output.pending" >/dev/null
    mv "$local_output.pending" "$local_output"
}

python3 -u "$runner" --study paired-confirm --controls-only
wait_for_job "$(remote "cat '$dev/verify-job-id'")"
copy_aggregate "$dev/verified-aggregate.json" "$artifacts/paired-coverage-development-verified-20261130.json"
python3 - "$artifacts/paired-coverage-development-verified-20261130.json" <<'PY'
import json,sys
from pathlib import Path
report=json.loads(Path(sys.argv[1]).read_text())
assert report["strict"]["threads"]==12
assert report["strict"]["full_turns"]==12
arms={arm:n for arm,status,n in report["witness_counts"] if status=="confirmed"}
assert set(arms)=={"initial","society","solo"}
print(json.dumps({"development_witness_check":report["witness_counts"]}),flush=True)
PY

python3 -u "$runner" --study paired-confirm
job=$(remote "set -e; umask 077; cd '$confirmation'; if [ ! -s verify-job-id ]; then
  sbatch --parsable --job-name=verify-witness-120 --account=__COMPLETENESS_SLURM_ACCOUNT__ --partition=gpu --qos=normal     --time=00:25:00 --cpus-per-task=4 --mem=14G --gres=gpu:rtx_3090:1 --output='$confirmation/verify-%j.log'     verify.slurm '$confirmation' > verify-job-id; fi; cat verify-job-id")
wait_for_job "$job"
copy_aggregate "$confirmation/verified-aggregate.json" "$artifacts/paired-coverage-confirmation-verified-20261130.json"

if ! remote "test -s '$audit/scoring/manifest.json'"; then
    remote "umask 077; python3 '$audit/audit_live.py' prepare"
fi
python3 -u "$runner" --study paired-confirm-audit
