"""Small adapter for an OpenAI-compatible chat endpoint."""
import json, os, urllib.request
from pathlib import Path

P = Path(__file__).resolve().parents[2] / "prompts/paper/generation"


class Client:
    def __init__(self):
        self.url = os.environ["MODEL_URL"].rstrip("/")
        self.models = json.loads(os.environ.get("MODEL_NAMES", "{}"))

    def request(self, path, data):
        model = data["model"]
        name = self.models.get(model, model)
        payload = dict(data, model=name)
        if model == "deepseek-flash":
            payload.pop("chat_template_kwargs", None)
            payload["thinking"] = {"type": "disabled"}
        headers = {"Content-Type": "application/json"}
        if os.getenv("MODEL_KEY"):
            headers["Authorization"] = "Bearer " + os.environ["MODEL_KEY"]
        req = urllib.request.Request(
            self.url + path, json.dumps(payload).encode(), headers
        )
        with urllib.request.urlopen(req, timeout=300) as response:
            result = json.load(response)
        if result["model"] != name:
            raise ValueError("Unexpected served model")
        return dict(result, model=model, served_name=name)

    def complete(self, model, prompt, cap):
        messages = [
            dict(role="system", content=(P / "system.txt").read_text().strip()),
            dict(role="user", content=prompt),
        ]
        response = self.request(
            "/chat/completions",
            dict(
                model=model,
                messages=messages,
                max_tokens=cap,
                temperature=0.6,
                chat_template_kwargs={"enable_thinking": False},
            ),
        )
        choice = response["choices"][0]
        text = choice["message"]["content"].strip()
        if not text:
            raise ValueError("Empty reply")
        return dict(
            text=text,
            requested_model=model,
            served_model=response["model"],
            served_name=response["served_name"],
            stop=choice["finish_reason"],
            usage=response["usage"],
        )
