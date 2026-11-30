#!/usr/bin/env bash
set -euo pipefail

base=__COMPLETENESS_ARCHIVE__/interview-design-20261118
trial="$base/brainstorming-confirmation-20261130-v1"
audit="$base/brainstorming-confirmation-audit-20261130-v1"
runner=experiments/matched-start-20261127/score_run.py
notes=paper-notes/completeness-fast-track-20261127

remote() {
    ssh -o BatchMode=yes -o ServerAliveInterval=10 -o ServerAliveCountMax=2 __COMPLETENESS_SSH_HOST__ "$1"
}

job=$(remote "cat '$trial/job-id'")
job=${job%%;*}
[[ "$job" =~ ^[0-9]+$ ]]
while true; do
    state=$(remote "sacct -n -X -j '$job' -o State -P")
    case "$state" in
        *FAILED*|*CANCELLED*|*TIMEOUT*|*OUT_OF_MEMORY*|*NODE_FAIL*|*BOOT_FAIL*)
            printf 'Generation stopped with %s\n' "$state" >&2
            exit 1;;
    esac
    status=$(remote "umask 077; python3 '$trial/live.py' prepare")
    printf '%s\n' "$status"
    code=$(python3 -c 'import json,sys; print(int(json.load(sys.stdin)["complete"]))' <<< "$status")
    if [[ "$code" == 1 ]]; then
        python3 -u "$runner" --study brainstorm-confirm
        break
    fi
    if remote "test -s '$trial/scoring/manifest.json'"; then
        python3 -u "$runner" --study brainstorm-confirm --max-packets 1000
    fi
    sleep 55
done
verify=$(remote "set -e; umask 077; cd '$trial'; if [ ! -s verify-job-id ]; then
    sbatch --parsable --job-name=bs-witness --account=__COMPLETENESS_SLURM_ACCOUNT__ --partition=gpu --qos=normal \
       --time=00:25:00 --cpus-per-task=4 --mem=14G --gres=gpu:rtx_3090:1 --output='$trial/verify-%j.log' \
       verify.slurm '$trial' > verify-job-id; fi; cat verify-job-id")
verify=${verify%%;*}
while ! remote "test -s '$trial/verified-aggregate.json'"; do
    state=$(remote "sacct -n -X -j '$verify' -o State -P")
    case "$state" in
        *FAILED*|*CANCELLED*|*TIMEOUT*|*OUT_OF_MEMORY*|*NODE_FAIL*|*BOOT_FAIL*)
            printf 'Witness verification stopped with %s\n' "$state" >&2
            exit 1;;
        COMPLETED) printf 'Completed verifier has no aggregate\n' >&2; exit 1;;
    esac
    sleep 30
done
target="$notes/brainstorming-confirmation-verified-20261130.json"
remote "cat '$trial/verified-aggregate.json'" > "$target.pending"
python3 -m json.tool "$target.pending" >/dev/null
mv "$target.pending" "$target"

if ! remote "test -s '$audit/scoring/manifest.json'"; then
    remote "umask 077; python3 '$audit/audit.py' prepare"
fi
python3 -u "$runner" --study brainstorm-audit
