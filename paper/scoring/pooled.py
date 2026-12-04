from pathlib import Path
from hashlib import sha256
import audit as base


def prompt(k):
    return (
        Path(__file__).resolve().parents[2] / "prompts/paper/additional" / (k + ".txt")
    ).read_text()


def batches(d, size):
    for i in range(0, len(d), size):
        yield {k: d[k] for k in list(d)[i : i + size]}


def divide(d):
    if len(d) < 2:
        raise ValueError("Unresolved singleton")
    return batches(d, (len(d) + 1) // 2)


def extract(question, answers, ids, call):
    sources = {}
    for m in base.MODELS:

        def one(batch):
            def parse(obj):
                rows = []
                for i, t in obj["rows"]:
                    i = base.number(i)
                    if i not in batch or not isinstance(t, str) or not t.strip():
                        raise ValueError("proposal")
                    rows.append((ids[i], t.strip()))
                return rows

            try:
                rows = base.ask(
                    call, m, base.EXTRACT, dict(question=question, answers=batch), parse
                )
            except ValueError:
                for part in divide(batch):
                    one(part)
                return
            for i, t in rows:
                sources.setdefault(t, []).append([m, i])

        for batch in batches({i: answers[k] for i, k in ids.items()}, 6):
            one(batch)
    return sources


def group(question, candidates, m, call):
    groups = {}

    def one(batch):
        def parse(obj):
            links = {}
            for i, j in obj["rows"]:
                i, j = map(base.number, (i, j))
                if i in links:
                    raise ValueError("duplicate")
                links[i] = j
            if links.keys() != batch.keys():
                raise ValueError("missing")
            for i, j in links.items():
                if j not in groups and (j > i or links.get(j) != j):
                    raise ValueError("invalid link")
            return links

        try:
            links = base.ask(
                call,
                m,
                prompt("group"),
                dict(
                    question=question,
                    previous={i: candidates[i] for i in groups},
                    new=batch,
                ),
                parse,
            )
        except ValueError:
            for part in divide(batch):
                one(part)
            return
        for i in batch:
            groups.setdefault(links[i], []).append(i)

    for batch in batches(candidates, 32):
        one(batch)
    return groups


def screen(question, positions, refs, starts, m, call):
    ri, si = base.numbered(sorted(refs)), base.numbered(sorted(starts))
    decisions = {}

    def one(batch):
        def parse(obj):
            out = {}
            for i, d, j in obj["rows"]:
                i = base.number(i)
                if i in out:
                    raise ValueError("duplicate")
                if d in ("reference", "start"):
                    j = (ri if d == "reference" else si)[base.number(j)]
                elif (
                    d not in ("additional", "irrelevant", "incomplete", "uncertain")
                    or j != None
                ):
                    raise ValueError("decision")
                out[i] = (d, j)
            if out.keys() != batch.keys():
                raise ValueError("missing")
            return out

        try:
            out = base.ask(
                call,
                m,
                prompt("screen"),
                dict(
                    question=question,
                    reference={i: refs[k] for i, k in ri.items()},
                    start={i: starts[k] for i, k in si.items()},
                    candidates=batch,
                ),
                parse,
            )
        except ValueError:
            for part in divide(batch):
                one(part)
            return
        decisions.update(out)

    for batch in batches(positions, 24):
        one(batch)
    return decisions


def evidence(question, positions, passages, ids, m, call):
    found = {i: {} for i in positions}

    def one(batch, answers):
        def parse(obj):
            rows = []
            for row in obj["rows"]:
                i, j, a, b = map(base.number, row)
                if i not in batch or not 1 <= a <= b <= len(answers[j]):
                    raise ValueError("span")
                rows.append((i, j, a, b))
            return rows

        try:
            rows = base.ask(
                call,
                m,
                prompt("evidence"),
                dict(question=question, positions=batch, answers=answers),
                parse,
            )
        except ValueError:
            if len(answers) >= len(batch):
                for part in divide(answers):
                    one(batch, part)
            else:
                for part in divide(batch):
                    one(part, answers)
            return
        for i, j, a, b in rows:
            found[i][ids[j]] = [a, b]

    for batch in batches(positions, 16):
        for answers in batches(passages, 32):
            one(batch, answers)
    return found


def audit(question, references, initial, answers, call):
    ids = base.numbered(sorted(answers))
    passages = {i: base.segments(answers[k]) for i, k in ids.items()}
    sources = extract(question, answers, ids, call)
    candidates = base.numbered(
        sorted(sources, key=lambda s: sha256(s.encode()).digest())
    )
    decisions = {}
    for m in base.MODELS:
        groups = group(question, candidates, m, call)
        labels = screen(
            question, {i: candidates[i] for i in groups}, references, initial, m, call
        )
        found = evidence(
            question,
            {i: candidates[i] for i, (d, j) in labels.items() if d == "additional"},
            passages,
            ids,
            m,
            call,
        )
        result = []
        for i, g in groups.items():
            d, j = labels[i]
            if d == "additional" and not found[i]:
                d = "incomplete"
            result.append(
                dict(
                    candidates=g,
                    position=candidates[i],
                    decision=d,
                    nearest=j,
                    witnesses=found.get(i, {}),
                )
            )
        decisions[m] = result
    return dict(candidates=candidates, sources=sources, decisions=decisions)
