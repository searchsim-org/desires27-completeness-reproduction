import subprocess


def ssh(cluster, command, payload=None):
    return subprocess.run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=12", cluster["host"], command],
        input=payload if payload is not None else b"",
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
