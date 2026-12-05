"""Run the fixed Gemma 4 matrix from the cluster through the configured gateway."""
from study_prompts import prompt as _prompt
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.parse import urlsplit
import urllib.error
import urllib.request

import generation

PROFILE = Path("__COMPLETENESS_GATEWAY_PROFILE__")


def main():
    assert os.environ.get("SLURM_JOB_ID")
    keys = {"__COMPLETENESS_GATEWAY_TOKEN_KEY__", "__COMPLETENESS_GATEWAY_URL_KEY__"}
    env = {k.strip(): v.strip().strip(chr(34)+chr(39)) for k, _, v in
           (line.partition("=") for line in PROFILE.read_text().splitlines()) if k.strip() in keys}
    base = env["__COMPLETENESS_GATEWAY_URL_KEY__"].rstrip("/")
    assert urlsplit(base).scheme == "https" and str(urlsplit(base).hostname).endswith("__COMPLETENESS_GATEWAY_DOMAIN__")
    if not base.endswith("/v1"):
        base += "/v1"
    headers = {"Authorization": "Bearer " + env["__COMPLETENESS_GATEWAY_TOKEN_KEY__"], "Content-Type": "application/json"}
    plan = generation.load(generation.ROOT / "generation-plan.remote.json")
    assert plan["model"] == "gemma4-31b-it"

    def group(params):
        fold, mode, slots = params
        for slot in range(slots):
            path = generation.ROOT / "generations" / f"{fold}-{mode}-{slot}.json"
            if path.exists():
                continue
            command = ["python3", str(generation.ROOT/"generation.py"), "next", str(fold), mode, str(slot)]
            row = json.loads(subprocess.check_output(command))
            message = _prompt('brainstorming-family-20261124', 'gateway.38.22')
            request = {"model": plan["model"], "messages": [{"role": "user", "content": message + row["prompt"]}],
                       "max_tokens": 4096 if mode == "single" else 768}
            req = urllib.request.Request(base+"/chat/completions", headers=headers, data=json.dumps(request).encode())
            for attempt in range(2):
                try:
                    with urllib.request.urlopen(req, timeout=240) as response:
                        result = json.load(response)
                    break
                except urllib.error.HTTPError as error:
                    if error.code not in (429, 500, 502, 503, 504) or attempt == 1:
                        raise
                except (TimeoutError, urllib.error.URLError):
                    if attempt == 1:
                        raise
                time.sleep(12)
            choice = result["choices"][0]
            text = choice["message"]["content"]
            assert isinstance(text, str) and text.strip()
            usage = result["usage"]
            generation.save(path, {"model": plan["model"], "served_model": result["model"], "text": text,
                                   "finish_reason": choice.get("finish_reason"), "provider_usage": {
                                       "input_tokens": usage["prompt_tokens"],
                                       "output_tokens": usage["completion_tokens"]}})
            print(json.dumps(dict(fold=fold, arm=mode, slot=slot)), flush=True)

    items = [(q, arm, count) for arm, count in generation.ARMS.items() for q in range(5)]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(group, items))
    assert len(list((generation.ROOT/"generations").glob("*.json"))) == 105


if __name__ == "__main__":
    main()
