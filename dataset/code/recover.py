import json, hashlib
from collections import defaultdict


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def recover(folder, refs, answers, wanted):
    ids = sorted(refs, key=sha)
    found = defaultdict(set)
    by_text = {sha(answers[a]): a for a in wanted}
    for p in sorted((folder / "calls").glob("*.json")):
        data = json.loads(p.read_text())
        material = data["inputs"]
        chunks = [ids[i : i + 12] for i in range(0, len(ids), 12)]
        choices = [
            b
            for b in chunks
            if all(
                int(k) <= len(b) and refs[b[int(k) - 1]] == v
                for k, v in material["references"].items()
            )
        ]
        if len(choices) != 1:
            continue
        keys = choices[0]
        try:
            choice = data["response"]["choices"][0]
            if choice["finish_reason"] != "stop":
                continue
            s = choice["message"]["content"]
            obj = json.loads(s[s.index("{") : s.rindex("}") + 1])
            if sorted(map(int, obj["checked"])) != sorted(
                map(int, material["answers"])
            ):
                continue
            for a, r, label, i, j in obj["rows"]:
                parts = material["answers"][str(int(a))]
                k = by_text.get(
                    sha("".join(parts[str(t)] for t in range(1, len(parts) + 1)))
                )
                ref = keys[int(r) - 1]
                grade = {"F": 2, "P": 1, "U": None}[label]
                if (
                    k
                    and wanted[k][ref] == grade
                    and grade
                    and 1 <= int(i) <= int(j) <= len(parts)
                ):
                    found[k, ref].add((int(i), int(j)))
        except (KeyError, ValueError, TypeError, AttributeError, IndexError):
            continue
    return found
