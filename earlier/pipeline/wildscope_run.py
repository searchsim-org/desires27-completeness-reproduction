from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path, PurePosixPath
import re
import shlex
import sys
import tarfile

from cluster_config import configure_source
from study_remote import ssh

ROOT = Path(__file__).resolve().parents[1]
GENERATION = "brainstorming-confirmation-20261130-v1"
AUDIT = "brainstorming-confirmation-audit-20261130-v1"
GENERATION_FILES = ("generate.py", "score.py", "live.py", "paired.py", "hybrid.py", "verify_live.py")
AUDIT_FILES = ("audit.py", "score.py", "live.py", "paired.py", "hybrid.py", "verify_live.py")


def source_file(group, name):
    key = f"{group}/{name}"
    aliases = json.loads((ROOT.parent / "config" / "source-aliases.json").read_text())
    return ROOT / "pipeline" / aliases.get(key, f"archive/{key}")


def bundle(name, cluster):
    files = {f"{name}/{filename}": source_file(GENERATION, filename) for filename in GENERATION_FILES}
    audit = f"{name}-audit"
    files.update({f"{audit}/{filename}": source_file(AUDIT, filename) for filename in AUDIT_FILES})
    files[f"{name}/protocol.md"] = ROOT / "data/protocols/brainstorming-confirmation-20261130.md"
    files[f"{name}/study_prompts.py"] = ROOT / "pipeline/study_prompts.py"
    for path in (ROOT / "prompts").glob("*.json"):
        files[f"{name}/prompts/{path.name}"] = path
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as stream:
        for filename, path in files.items():
            contents = path.read_bytes()
            if path.suffix == ".py":
                contents = configure_source(contents, cluster)
            if filename == f"{audit}/audit.py":
                contents = contents.replace(GENERATION.encode(), name.encode())
            entry = tarfile.TarInfo(filename)
            entry.mode = 0o600
            entry.size = len(contents)
            stream.addfile(entry, io.BytesIO(contents))
    return data.getvalue()


def decode(output):
    return json.loads(output)


def grade(cluster, prefix, directory, model):
    sys.path.insert(0, str(ROOT / "pipeline" / "membership-direct-20261122"))
    import grade_via_subscription as relay

    relay.ROOT = str(directory)
    relay.MODEL = model
    relay.CLI_OPTIONS = ["--disable", "shell_tool", "--disable", "multi_agent", "--disable", "skill_search"]
    relay.remote = lambda args, payload=None: ssh(cluster, f"{prefix} {shlex.join(args)}", payload)
    state = relay.score("status")
    if state["preflight"] is None:
        packet = decode(relay.remote(["cat", str(directory / "scoring/preflight-manifest.json")]))
        assert packet["model"] == model
        relay.grade("check", packet["packets"]["check"]["sha256"])
        state = relay.score("status")
    if not state["preflight"]["passed"]:
        raise ValueError("The judge failed the controls.")
    if set(state["first"]) != set(state["validated"]):
        raise ValueError("A saved first response is missing its validator receipt.")
    manifest = decode(relay.remote(["cat", str(directory / "scoring/manifest.json")]))
    assert manifest["model"] == model
    pending = [(label, entry["sha256"]) for label, entry in manifest["packets"].items()
               if label not in state["first"]]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for number, outcome in enumerate(pool.map(lambda case: relay.grade(*case), pending), 1):
            if number % 25 == 0 or number == len(pending):
                print(f"{number}/{len(pending)} packets saved.", flush=True)
    print(f"{len(manifest['packets'])} packets have validator receipts.")


def save_aggregate(directory, name, raw):
    result = decode(raw)
    if result.get("overton_reserve_opened") is not False:
        raise ValueError("Unexpected aggregate metadata.")
    output = ROOT / "build" / "fresh" / directory.name
    output.mkdir(parents=True, exist_ok=True)
    file = output / name
    file.write_text(json.dumps(result, indent=2) + "\n")
    print(file)


def run_stage(stage, name, cluster):
    if not re.fullmatch(r"repro-[a-z0-9][a-z0-9-]{0,46}", name):
        raise ValueError("Use a new run name beginning with repro-.")
    archive = PurePosixPath(cluster["archive"])
    parent = archive / "interview-design-20261118"
    run, audit = parent / name, parent / f"{name}-audit"
    q = shlex.quote
    prefix = (f"env PYTHONPATH={q(str(run))} COMPLETENESS_PROMPTS={q(str(run / 'prompts'))} "
              "HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false")
    gpu = q(cluster["gpu_python"])

    def invoke(path, *args):
        return ssh(cluster, f"{prefix} {shlex.join(['python3', str(path), *args])}")

    def status():
        job = q(str(run / "job-id"))
        command = f'if test -s {job}; then sacct -n -X -P -j "$(cat {job})" -o State; fi'
        return ssh(cluster, command).decode()

    def submit(filename, shell, minutes, array=False):
        job_file = q(str(run / filename))
        command = ["sbatch", "--parsable", f"--time=00:{minutes}:00", "--cpus-per-task=4",
                   "--mem=24G", f"--gres={cluster['gpu']}", f"--account={cluster['account']}",
                   f"--partition={cluster['partition']}", f"--qos={cluster['qos']}",
                   f"--output={run}/job-%A-%a.log"]
        if array:
            command += ["--array=0-11"]
        command += ["--wrap", "umask 077; " + shell]
        line = (f"set -e; umask 077; if test -s {job_file}; then cat {job_file}; else "
                f"receipt=$({shlex.join(command)}); "
                f'printf "%s\\n" "${{receipt%%;*}}" > {job_file}; cat {job_file}; fi')
        print(ssh(cluster, line).decode().strip())

    if stage == "stage":
        payload = bundle(name, cluster)
        ssh(cluster, (f"set -e; umask 077; cd {q(str(parent))}; "
                      f"test ! -e {q(name)}; test ! -e {q(audit.name)}; tar -xf -"), payload)
        print(invoke(run / "generate.py", "freeze").decode().strip())
        print(invoke(run / "score.py", "prepare-controls").decode().strip())
        print(invoke(audit / "score.py", "prepare-controls").decode().strip())
    elif stage == "submit":
        ssh(cluster, f"test -s {q(str(run / 'plan.remote.json'))}")
        cache = q(str(run / "cache"))
        extra = (f"env OMP_NUM_THREADS=4 TRITON_CACHE_DIR={cache}/triton "
                 f"TORCHINDUCTOR_CACHE_DIR={cache}/inductor CUDA_CACHE_PATH={cache}/cuda "
                 f"XDG_CACHE_HOME={cache}/xdg")
        shell = (f"{prefix} {extra} {gpu} -u {q(str(run / 'generate.py'))} "
                 'run --shard "${SLURM_ARRAY_TASK_ID:?}"')
        submit("job-id", shell, "55", array=True)
    elif stage == "status":
        print(status().strip() or "Generation has not been submitted.")
        count = f"find {q(str(run))} -maxdepth 1 -name '*-thread-*.remote.json' | wc -l"
        print(f"Generation traces: {int(ssh(cluster, count))}/120")
    elif stage == "score":
        state = status().split()
        if not state or any(value != "COMPLETED" for value in state):
            raise ValueError("Wait for all twelve generation tasks to complete.")
        prepared = decode(invoke(run / "live.py", "prepare"))
        if not prepared["complete"]:
            raise ValueError("One or more generation trace files are missing.")
        grade(cluster, prefix, run, "gpt-6.1-sol")
        save_aggregate(run, "primary.json", invoke(run / "live.py", "aggregate"))
        verifier = (f"{prefix} {gpu} -u {q(str(run / 'verify_live.py'))} > "
                    f"{q(str(run / 'verified-aggregate.pending'))} && "
                    f"mv {q(str(run / 'verified-aggregate.pending'))} "
                    f"{q(str(run / 'verified-aggregate.json'))}")
        submit("verify-job-id", verifier, "25")
    else:
        if not ssh(cluster, f"if test -s {q(str(run / 'verified-aggregate.json'))}; then printf yes; fi"):
            raise ValueError("The evidence verification job is pending. Check its Slurm receipt.")
        ready = decode(invoke(audit / "score.py", "status"))["ready"]
        if not ready:
            print(invoke(audit / "audit.py", "prepare").decode().strip())
        grade(cluster, prefix, audit, "gpt-6.1-terra")
        save_aggregate(run, "audit.json", invoke(audit / "audit.py", "aggregate"))
