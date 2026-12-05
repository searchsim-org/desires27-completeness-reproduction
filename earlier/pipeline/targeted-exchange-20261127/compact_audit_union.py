"""Mask every observed grade disagreement from both compact audits."""
import compact_membership as comparison
import json


def disagreements(root, score, banks):
    directory = root / "scoring"
    assert score.load(directory / "measurement-preflight.json")["passed"]
    manifest = score.load(directory / "manifest.json")
    keys = directory / "primary-labels.remote.json"
    assert score.sha(keys) == manifest["audit_spec_sha256"]
    original = score.load(keys)["cases"]
    disputed = set()
    for label, packet in manifest["packets"].items():
        votes = score.load(directory / "responses" / (label + ".validated.remote.json"))["grades"]
        assert votes.keys() == set(packet["case_ids"])
        for cid, vote in votes.items():
            item = original[cid]
            row, arm, idx = item["key"], item["arm"], item["index"]
            assert grades(banks[row], arm)[idx] == item["first"]
            if vote != item["first"]:
                disputed.add((row, arm, idx))
    return disputed, len(original)


def grades(row, arm):
    return row["start"] if arm == "start" else row["arms"][arm]["grades"]


if __name__ == "__main__":
    selected, random, plan = comparison.methods()
    banks = comparison.merge(selected, random)
    disputes, counts = set(), {}
    for name in ("targeted-exchange-compact-audit-20261127-v1",
                 "targeted-exchange-compact-factorial-audit-20261127-v1"):
        change, counts[name] = disagreements(comparison.ROOT.with_name(name), selected.score, banks)
        disputes.update(change)
    for row, arm, idx in disputes:
        grades(banks[row], arm)[idx] = "U"
    result = comparison.summarize(selected, random, banks)
    result.update(unique_disputed_grades=len(disputes), decisions_by_audit=counts)
    print(json.dumps(result))
