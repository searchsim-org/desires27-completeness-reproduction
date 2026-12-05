import json
from pathlib import Path
from shutil import copy2

from cluster_config import configure_source

ROOT = Path(__file__).resolve().parents[1]


def source_files():
    paths = ROOT / "pipeline"
    aliases = json.loads((ROOT.parent / "config" / "source-aliases.json").read_text())
    return {**{name: paths / path for name, path in aliases.items()},
            **{str(path.relative_to(paths / "archive")): path
               for path in (paths / "archive").glob("*/*") if path.is_file()}}


def export(study, output, cluster=None):
    modules = {name.split("/", 1)[1]: path for name, path in source_files().items()
               if name.split("/", 1)[0] == study}
    if not modules:
        raise ValueError(f"No archived source snapshot named {study}.")
    relative = output.resolve().relative_to(ROOT.parent) if output.resolve().is_relative_to(ROOT.parent) else None
    if cluster is not None and relative is not None and relative.parts[:1] not in {("build",), (".local",)}:
        raise ValueError("Write configured source under build/, .local/, or outside the package.")
    files = {name: path.read_bytes() for name, path in modules.items()}
    if cluster is not None:
        files = {name: configure_source(contents, cluster) for name, contents in files.items()}
    output.mkdir(parents=True, exist_ok=False)
    for name, contents in sorted(files.items()):
        (output / name).write_bytes(contents)
    copy2(ROOT / "pipeline" / "study_prompts.py", output)
    prompts = output / "prompts"
    prompts.mkdir()
    for path in (ROOT / "prompts").glob("*.json"):
        copy2(path, prompts)
    print(f"Exported {len(modules)} study files to {output.resolve()}.")
