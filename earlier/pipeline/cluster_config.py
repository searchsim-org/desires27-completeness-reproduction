import os
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[2]
FIELDS = {
    "ARCHIVE": "archive",
    "CREDENTIAL_DIR": "credential_dir",
    "GATEWAY_DOMAIN": "gateway_domain",
    "GATEWAY_PROFILE": "gateway_profile",
    "GATEWAY_TOKEN_KEY": "gateway_token_key",
    "GATEWAY_URL_KEY": "gateway_url_key",
    "GPU_PYTHON": "gpu_python",
    "MODEL_CACHE": "model_cache",
    "SLURM_ACCOUNT": "account",
    "SSH_HOST": "host",
}
PLACEHOLDER = re.compile(rb"__COMPLETENESS_([A-Z_]+)__")
SAFE = re.compile(r"[A-Za-z0-9_./:@+-]+")


def load_cluster(**overrides):
    configured = os.environ.get("COMPLETENESS_CLUSTER_CONFIG")
    local = ROOT / "config" / "cluster.local.toml"
    if configured:
        path = Path(configured).expanduser()
        cluster = tomllib.loads(path.read_text())
    else:
        cluster = tomllib.loads(local.read_text()) if local.exists() else {}
    cluster.update({k: v for k, v in overrides.items() if v is not None})
    if not {"host", "archive"} <= cluster.keys():
        raise ValueError("Create config/cluster.local.toml from config/cluster.example.toml.")
    for key, value in cluster.items():
        if not isinstance(value, str) or not SAFE.fullmatch(value) or value.startswith("-"):
            raise ValueError(f"Invalid cluster setting: {key}")
    if not Path(cluster["archive"]).is_absolute():
        raise ValueError("The cluster archive path must be absolute.")
    return cluster


def configure_source(contents, cluster):
    def substitute(match):
        field = FIELDS[match[1].decode()]
        if field not in cluster:
            raise ValueError(f"Set {field} in config/cluster.local.toml.")
        return cluster[field].encode()

    return PLACEHOLDER.sub(substitute, contents)
