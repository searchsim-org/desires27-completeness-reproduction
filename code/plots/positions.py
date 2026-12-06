import sys
import csv
from pathlib import Path
import duckdb
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.manifold import TSNE

if len(sys.argv) != 2:
    raise SystemExit("Usage: python positions.py DATA_DIRECTORY")
out = Path(__file__).resolve().parents[2] / "build/maps"
out.mkdir(parents=True, exist_ok=True)
db = duckdb.connect()
q = db.execute
for p in Path(sys.argv[1]).glob("*.parquet"):
    q(f"create view {p.stem} as from '{p}'")
q(
    """create temp table sample as with n as (select question_id,sum(additional) n from additional_counts where track='controlled' and allowance='high' and judge='both' group by 1),
a as (select question_id,count(*) a from read_additions where track='controlled' and allowance='high' group by 1)
select question_id,community from shared_start join n using(question_id) left join a using(question_id)
where coalesce(a,0)=n qualify row_number() over(partition by community order by question_id)<=5"""
)
q(
    """create temp view ends as select question_id,method,max(turn) last_turn from coverage join sample using(question_id) where track='controlled' and judge='gemma' and tokens<=84000 group by all"""
)
q(
    """create temp view extra as select a.question_id,a.method,a.gemma_candidate_id,a.additional_position,min(e.turn) t
from read_additions a join sample using(question_id)
join additional_evidence g on g.track=a.track and g.question_id=a.question_id and g.representative::int=a.gemma_candidate_id::int and g.judge='gemma4-31b-it'
join additional_evidence b on b.track=a.track and b.question_id=a.question_id and b.representative::int=a.qwen_candidate_id::int and b.judge='qwen38-27b' and b.answer_id=g.answer_id
join exchanges e on e.track=a.track and e.question_id=a.question_id and e.method=a.method and e.answer_id=g.answer_id
join ends z on z.question_id=a.question_id and z.method=a.method
where a.track='controlled' and a.allowance='high' and e.turn between 1 and z.last_turn group by all"""
)
methods = ["no-access", "access", "gemma4-31b-it", "qwen38-27b"]

points = {
    (i, "r", str(k)): s
    for i, k, s in q(
        "select question_id,reference_id,reference_position from task_references join sample using(question_id) order by 1,2"
    ).fetchall()
}
nr = len(points)
hits = {m: {} for m in methods}
for i, m, k, s, t in q("from extra order by 1,2,3").fetchall():
    key = i, "a", str(k)
    points[key] = s
    hits[m][key] = ("^", t)
for m in methods:
    assert (
        len(hits[m])
        == q(
            "select sum(additional) from additional_counts join sample using(question_id) where track='controlled' and allowance='high' and judge='both' and method=?",
            [m],
        ).fetchone()[0]
    )
additions = hits


def cumulative(judge):
    hits = {m: dict(additions[m]) for m in methods}
    for i, m, k, p, f, l in q(
        """select question_id,method,reference_id,first_partial,first_full,last_turn from discovery join ends using(question_id,method) where track='controlled' and judge=?""",
        [judge],
    ).fetchall():
        key = i, "r", str(k)
        if f is not None and f <= l:
            hits[m][key] = ("o", f)
        elif p is not None and p <= l:
            hits[m][key] = ("D", p)
    counts = q(
        """select question_id,method,"full",partial_only,reference_size from coverage join ends using(question_id,method) where track='controlled' and judge=? and turn=last_turn and tokens<=84000""",
        [judge],
    ).fetchall()
    assert len(counts) == 40
    for i, m, f, p, n in counts:
        assert sum(k[0] == i and k[1] == "r" for k in points) == n
        for symbol, count in [("o", f), ("D", p)]:
            assert (
                sum(k[0] == i and v[0] == symbol for k, v in hits[m].items()) == count
            )
    return hits


texts = list(dict.fromkeys(points.values()))
X = TfidfVectorizer(
    analyzer="char_wb", max_df=0.65, ngram_range=(3, 5), sublinear_tf=True
).fit_transform(texts)
coords = TSNE(
    metric="cosine", init="random", perplexity=25, random_state=17, learning_rate="auto"
).fit_transform(X)
lookup = dict(zip(texts, coords))
xy = {k: lookup[v] for k, v in points.items()}


def write(judge):
    hits = cumulative(judge)
    with (out / ("map.csv" if judge == "qwen" else "map-gemma.csv")).open(
        "w", newline=""
    ) as f:
        w = csv.writer(f)
        w.writerow(["question", "type", "id", "x", "y", "method", "symbol", "turn"])
        for k, v in xy.items():
            for m in methods:
                w.writerow([*k, *v, m, *hits[m].get(k, ("", ""))])


write("qwen")
write("gemma")
