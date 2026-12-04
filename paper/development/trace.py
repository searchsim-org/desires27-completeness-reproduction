"""Show which positions a method first expresses in full at each turn."""
import argparse
from check import covered, read

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("question", type=int, choices=range(1, 13))
    p.add_argument("method")
    a = p.parse_args()
    q = read(f"question-{a.question:02}")
    if a.method not in q["methods"]:
        p.error(", ".join(q["methods"]))
    m = q["methods"][a.method]
    seen = covered(q, q["start"])
    cost = q["setup"]
    print("turn,tokens,added,total,position_indices")
    print(0, cost, len(seen), len(seen), " ".join(map(str, sorted(seen))), sep=",")
    turn = 0
    for k in m["calls"]:
        cost += q["calls"][k]["tokens"]
        if k not in m["answers"]:
            continue
        turn += 1
        new = covered(q, [k]) - seen
        seen.update(new)
        print(turn, cost, len(new), len(seen), " ".join(map(str, sorted(new))), sep=",")
