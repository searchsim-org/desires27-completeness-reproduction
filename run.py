#!/usr/bin/env python3
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import subprocess
import sys
import tomllib

ROOT = Path(__file__).resolve().parent
EARLIER = ROOT / "earlier"
sys.path.insert(0, str(EARLIER / "pipeline"))

from cluster_config import load_cluster
from publication.tables import build
from study_remote import ssh


def config(name):
    with (ROOT / "config" / f"{name}.toml").open("rb") as stream:
        return tomllib.load(stream)


def verify():
    manifest = json.loads((ROOT / "config" / "checksums.json").read_text())
    differences = []
    for name, expected in manifest.items():
        path = ROOT / name
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected:
            differences.append(name)
    if differences:
        raise ValueError("Files differ from the package inventory:\n" + "\n".join(differences))
    print(f"Verified {len(manifest)} source and result files.")


def replay_command(base, spec):
    if "file" in spec:
        return ["cat", str(base / spec["file"])]
    source = base / spec["script"]
    if "intercept_save" not in spec:
        return ["python3", str(source), *spec.get("args", [])]
    emit = """
from contextlib import redirect_stdout
import json
import sys
from pathlib import Path

path, output = map(Path, sys.argv[1:])
sys.path.insert(0, str(path.parent))
import measure

results = []

def save(path, data):
    if path.name != str(output):
        raise ValueError(f"Unexpected aggregate output {path}")
    results.append(data)

measure.score.save = save
with redirect_stdout(sys.stderr):
    measure.aggregate()
(result,) = results
print(json.dumps(result))
"""
    return ["python3", "-c", emit, str(source), spec["intercept_save"]]


def replay(names, base, output, cluster=None):
    sources = config("replays")
    output.mkdir(parents=True, exist_ok=True)
    failures = []
    for name in names:
        spec = sources[name]
        try:
            command = replay_command(base, spec)
            if cluster is not None:
                raw = ssh(cluster, shlex.join(command))
            elif "file" in spec:
                raw = (base / spec["file"]).read_bytes()
            else:
                raw = subprocess.check_output([sys.executable, *command[1:]])
            result = json.loads(raw)
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as error:
            failures.append(f"{name}: {error}")
            continue
        baseline = json.loads((EARLIER / "results" / spec["result"]).read_text())
        if baseline != result:
            failures.append(f"{name}: archive result differs from packaged aggregate")
            continue
        path = output / spec["result"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2) + "\n")
        print(f"{name}: matched ({'recomputed' if 'script' in spec else 'stored'}).", flush=True)
    if failures:
        raise ValueError("\n".join(failures))


def main():
    parser = argparse.ArgumentParser(description="Reproduce the completeness experiments.")
    subs = parser.add_subparsers(dest="command", required=True)
    materials = subs.add_parser("materials", help="Rebuild the earlier experiments’ tables and accumulation figure.")
    materials.add_argument("--results", type=Path, default=EARLIER / "results")
    materials.add_argument("--output", type=Path, default=ROOT / "build")
    materials.add_argument("--tables-only", action="store_true")
    subs.add_parser("verify", help="Check the packaged inputs and source files.")
    subs.add_parser("list", help="List the available archive replays.")
    export = subs.add_parser("export-code", help="Export the Python and prompt files for an archived study.")
    export.add_argument("study")
    export.add_argument("output", type=Path)
    export.add_argument("--configure", action="store_true", help="Use private cluster settings in the exported files.")
    archived = subs.add_parser("replay", help="Recompute or retrieve aggregates from an existing archive.")
    archived.add_argument("study", nargs="+", choices=["all", *config("replays")])
    archived.add_argument("--output", type=Path, default=ROOT / "build" / "replayed")
    archived.add_argument("--local-archive", type=Path, help="Read the archive on this machine.")
    archived.add_argument("--host")
    archived.add_argument("--archive")
    fresh = subs.add_parser("wildscope", help="Stage and run a fresh matched-brief confirmation.")
    fresh.add_argument("stage", choices=("stage", "submit", "status", "score", "audit"))
    fresh.add_argument("name", help="New run directory name.")
    fresh.add_argument("--host")
    fresh.add_argument("--archive")
    args = parser.parse_args()
    try:
        if args.command == "materials":
            os.environ.setdefault("MPLCONFIGDIR", str(args.output.resolve() / ".mplcache"))
            build(args.results, args.output, not args.tables_only)
            print(args.output.resolve())
        elif args.command == "verify":
            verify()
        elif args.command == "list":
            for name, spec in config("replays").items():
                print(name, "recompute" if "script" in spec else "stored")
        elif args.command == "export-code":
            from source_export import export
            export(args.study, args.output, load_cluster() if args.configure else None)
        elif args.command == "replay":
            names = config("replays") if "all" in args.study else args.study
            if args.local_archive is not None:
                if args.host or args.archive:
                    parser.error("--local-archive cannot be combined with --host or --archive")
                replay(names, args.local_archive.resolve(), args.output)
            else:
                cluster = load_cluster(host=args.host, archive=args.archive)
                replay(names, PurePosixPath(cluster["archive"]), args.output, cluster)
        else:
            from wildscope_run import run_stage
            run_stage(args.stage, args.name, load_cluster(host=args.host, archive=args.archive))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
