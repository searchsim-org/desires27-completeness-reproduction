"""Check how many archived probe requests survive independent slot validation."""
from collections import Counter
import json
import re

import run

MAX_WORDS = 30
MAX_CHARACTERS = 220


def validate_slots(text):
    """Keep role order and replace only the invalid slot with its fixed probe."""
    pattern = re.search(r"\[.*\]", text, re.S)
    if pattern is None:
        return list(run.FIXED), ["missing_array"] * len(run.FIXED)
    try:
        rows = json.loads(pattern.group())
    except ValueError:
        return list(run.FIXED), ["invalid_json"] * len(run.FIXED)
    if not isinstance(rows, list) or len(rows) != len(run.FIXED):
        return list(run.FIXED), ["wrong_slot_count"] * len(run.FIXED)

    probes, reasons = [], []
    used = set()
    for raw, fixed in zip(rows, run.FIXED, strict=True):
        probe = raw.strip() if isinstance(raw, str) else ""
        key = " ".join(probe.casefold().split())
        if not 5 <= len(probe.split()) <= MAX_WORDS or len(probe) > MAX_CHARACTERS:
            reason = "length"
        elif not probe.endswith("?") or probe.count("?") != 1 or "\n" in probe:
            reason = "question_format"
        elif key in used:
            reason = "duplicate"
        else:
            reason = "accepted"
        if reason == "accepted":
            used.add(key)
        probes.append(probe if reason == "accepted" else fixed)
        reasons.append(reason)
    return probes, reasons


def main():
    totals = Counter()
    for path in sorted(run.ROOT.glob("pair-*.remote.json")):
        entry = run.load(path)
        _, reasons = validate_slots(entry["router"]["text"])
        totals.update(reasons)
        totals["full_set_fallback_before"] += entry["fallback"]
        totals["full_set_fallback_after"] += "accepted" not in reasons
        totals["pairs"] += 1
    print(json.dumps(totals))


if __name__ == "__main__":
    main()
