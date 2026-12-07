"""Follow the first full match to each perspective in a single exchange."""
import argparse
from records import records


def trace(d, method, limit, judge):
    m = d["methods"]["followups"][method]
    ids = m["answers"] if limit == "all" else m["prefixes"][limit]
    hit = set()
    partial = set()
    unknown = set()
    spent = m["initial_setup_tokens"]
    print(
        "turn,call,tokens,new_full,total_full,partial_only,unresolved_without_full,first_full_ids"
    )
    for i, keys in enumerate([m["initial"]] + [[k] for k in ids]):
        before = hit.copy()
        for k in keys:
            c = d["calls"][k]
            if i:
                spent += c["input_tokens"] + c["output_tokens"]
            for r, v in d["judgments"][judge][c["answer"]].items():
                {2: hit, 1: partial, None: unknown}[v[0]].add(r)
        new = hit - before
        print(
            i,
            "interviews" if not i else keys[0],
            spent,
            len(new),
            len(hit),
            len(partial - hit),
            len(unknown - hit),
            " ".join(sorted(new)),
            sep=",",
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--id", default="854cd2f0d8")
    p.add_argument("--method", default="access")
    p.add_argument(
        "--limit", default="fixed16", choices=["fixed16", "low", "high", "all"]
    )
    p.add_argument("--judge", default="gemma", choices=["gemma", "qwen"])
    args = p.parse_args()
    matches = [r for r in records("controlled") if r["id"].startswith(args.id)]
    if len(matches) != 1:
        p.error("Use a unique question ID prefix")
    trace(matches[0], args.method, args.limit, args.judge)
