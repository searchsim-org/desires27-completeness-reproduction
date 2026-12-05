import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from random import Random

from studies.common import prompt, read, write
from studies.models import Client


def render(answers):
    return "\n".join(f"- {reply}" for reply in answers) or "(None)"


def words(text):
    return set(re.findall(r"\b[a-z]{5,}\b", text.lower()))


def running_list(answers):
    passages = set()
    for answer in answers:
        for passage in re.split(r"\n+|(?<=[.!?])\s+", answer):
            passage = re.sub(r"^[-*0-9. )]+", "", passage.strip())
            if len(passage.split()) >= 5:
                passages.add(passage)
    return "\n".join(f"- {p}" for p in sorted(passages)) or "(None)"


def run(example, client, output, design="sharing", nominate=False):
    if design not in ("sharing", "consultation"):
        raise ValueError("Unknown communication comparison")
    profiles = {p["id"]: p for p in example["profiles"]}
    order = example["speaker_order"]
    starts = example["starting_answers"]
    if len(set(order)) != 8 or set(order) != set(starts) or set(starts) != profiles.keys():
        raise ValueError("The speaker order must contain each common member once")
    question = example["question"]
    initial = {key: {k: v for k, v in example["answers"][key].items() if k != "judgments"} for key in starts}
    initial_text = render(initial[key]["text"] for key in starts)
    methods, answers = {}, dict(initial)

    def complete(key, model, message):
        path = output / "answers" / f"{key}.json"
        identity = sha256(message.encode()).hexdigest()
        if path.is_file():
            record = read(path)
            if (record["model"], record["prompt_sha256"]) != (model, identity):
                raise ValueError(f"Cached prompt or model differs for {key}")
        else:
            record = {**client.complete(model, message), "prompt_sha256": identity}
            write(path, record)
        answers[key] = record
        return record

    def role(member):
        p = profiles[member]
        return f'{p["name"]}, {p["role"]}. {p["standpoint"]}'

    def exchange(method, model=None):
        replies = []
        for slot, member in enumerate(order):
            key = f"{method}-{slot:02d}"
            history = render(answers[key]["text"] for key in replies) if method != "private" else "(None)"
            message = prompt("communication/exchange", question=question, role=role(member),
                             start=initial_text, history=history)
            complete(key, model or profiles[member]["model"], message)
            replies.append(key)
        return replies

    def consultation(method, solo=None):
        replies = []
        initial_replies = [initial[key]["text"] for key in starts]
        for slot in range(len(starts)):
            earlier = [answers[k]["text"] for k in replies]
            recent = earlier[-4:]
            position = slot
            if method == "selective":
                known = words(render(recent))
                position = max(range(len(starts)), key=lambda i:
                               len(words(initial_replies[i]) - known - words(render(initial_replies[:i]))))
            member = starts[position]
            task = ("Add a position the available answers have barely explored."
                    "\nPositions already raised in later answers:\n" + running_list(earlier))
            message = prompt("communication/consultation", question=question,
                             role="One agent exploring the question from multiple perspectives" if solo else role(member),
                             instruction=task, context=render(initial_replies + recent))
            key = f"{method}-{slot:02d}"
            complete(key, solo or profiles[member]["model"], message)
            replies.append(key)
        return replies

    families = list(dict.fromkeys(profiles[member]["model"] for member in starts))
    if design == "sharing":
        for method in ("shared", "private"):
            methods[method] = exchange(method)
        for model in families:
            methods[model] = exchange(model, model)
    else:
        for method in ("rotation", "selective"):
            methods[method] = consultation(method)
        for model in families:
            methods[model] = consultation(model, model)

    target = example.get("peer_completion_target") if design == "sharing" else None
    if target is None and nominate and design == "sharing":
        prompt_text = prompt("communication/choose-position", question=question,
                             answers=json.dumps({key: initial[key]["text"] for key in starts}, ensure_ascii=False))
        planner = complete("nomination", families[0], prompt_text)
        del answers["nomination"]
        response = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", planner["text"].strip())
        proposed = json.loads(response)
        if proposed is not None:
            author, quote, open_question = (proposed[k] for k in ("answer_id", "quote", "open_question"))
            if author not in initial or not quote.strip() or quote not in initial[author]["text"] or not open_question.strip():
                raise ValueError("The nomination must name a starting answer, quote it, and give an open question")
            peers = [p for p in starts if p != author and profiles[p]["model"] == profiles[author]["model"]]
            peer = Random(sha256(question.encode()).hexdigest()).choice(peers)
            target = {**proposed, "author": author, "peer": peer,
                      "planner_tokens": planner["input_tokens"] + planner["output_tokens"]}
    if target:
        author, peer = target["author"], target["peer"]
        if author == peer or profiles[author]["model"] != profiles[peer]["model"]:
            raise ValueError("The peer must be a different member from the same model family")
        if target["quote"] not in initial[author]["text"]:
            raise ValueError("The target must quote the original author's starting answer")
        task = prompt("communication/complete-position", question=question, quote=target["quote"],
                      open_question=target["open_question"])
        for method, member in (("original-author", author), ("peer", peer)):
            complete(method, profiles[member]["model"], task + "\n\nPerspective\n" + role(member))
            methods[method] = [method]
    result = {**{field: example[field] for field in ("discussion_id", "community", "track") if field in example},
              "question": question, "design": design, "profiles": list(profiles.values()), "starting_answers": starts,
              "speaker_order": order, "peer_completion_target": target, "methods": methods, "answers": answers}
    write(output / "trace.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description="Run communication comparisons from common starting answers.")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--example", type=int, default=1)
    parser.add_argument("--design", choices=("sharing", "consultation"), default="sharing")
    parser.add_argument("--nominate", action="store_true", help="Choose a completion target if the input has none.")
    args = parser.parse_args()
    data = read(args.input)
    if "examples" in data:
        if not 1 <= args.example <= len(data["examples"]):
            parser.error("--example is outside the input range")
        data = data["examples"][args.example - 1]
    result = run(data, Client(read(args.models)), args.output, args.design, args.nominate)
    print(json.dumps({method: len(keys) for method, keys in result["methods"].items()}))


if __name__ == "__main__":
    main()
