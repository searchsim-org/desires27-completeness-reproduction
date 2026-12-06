import csv
import sys
from pathlib import Path
import duckdb

if len(sys.argv) != 2:
    raise SystemExit("Usage: python overlap.py DATA_DIRECTORY")
data = Path(sys.argv[1])
here = Path(__file__).resolve().parents[2] / "build/maps"
here.mkdir(parents=True, exist_ok=True)
db = duckdb.connect()
q = db.execute
for name in [
    "coverage",
    "discovery",
    "groups",
    "additional_evidence",
    "eligible_replies",
    "additional_counts",
]:
    q(
        f"create view {name} as select * from '{data/name}.parquet' where track='controlled'"
    )
q(
    """create view ends as select question_id,method,judge,turn,reference_size,"full"
 from coverage where method in ('access','no-access') and tokens<=84000
 qualify row_number() over(partition by question_id,method,judge order by turn desc)=1"""
)
q(
    """create view refs as select question_id,judge,reference_id,
 bool_or(initial='full') initial_hit,
 bool_or(coalesce(first_full<=turn,false)) filter(method='no-access') p,
 bool_or(coalesce(first_full<=turn,false)) filter(method='access') s
 from discovery join ends using(question_id,method,judge) group by all"""
)
assert not q(
    """select 1 from discovery join ends using(question_id,method,judge)
group by question_id,judge,reference_id having count(*)<>2 or count(distinct method)<>2 or count(distinct initial)<>1"""
).fetchall()
assert not q("""select 1 from refs where initial_hit and not(p and s)""").fetchall()
for field, m in [("p", "no-access"), ("s", "access")]:
    assert not q(
        f"""select 1 from ends join (select question_id,judge,sum({field}) n,count(*) total from refs group by all) using(question_id,judge)
    where method='{m}' and (n<>"full" or total<>reference_size)"""
    ).fetchall()
q(
    """create view agreed as select distinct a.question_id,a.representative,e.method
 from groups a join groups b on a.question_id=b.question_id and list_sort(a.candidates)=list_sort(b.candidates)
 join additional_evidence ga on ga.question_id=a.question_id and ga.judge=a.judge and ga.representative=a.representative
 join additional_evidence qb on qb.question_id=b.question_id and qb.judge=b.judge and qb.representative=b.representative and qb.answer_id=ga.answer_id
 join eligible_replies e on e.question_id=a.question_id and e.answer_id=ga.answer_id
 where a.judge='gemma4-31b-it' and b.judge='qwen38-27b' and a.decision='additional' and b.decision='additional'
 and e.allowance='high' and e.method in ('access','no-access')"""
)
assert not q(
    """select 1 from additional_counts c left join (select question_id,method,count(*) n from agreed group by all) using(question_id,method)
 where c.allowance='high' and c.judge='both' and c.method in ('access','no-access') and coalesce(n,0)<>additional"""
).fetchall()
q(
    """create view extras as select question_id,representative,bool_or(method='no-access') p,bool_or(method='access') s from agreed group by all"""
)
rows = []
for judge in ["gemma", "qwen"]:
    row = q(
        """select count(distinct question_id),count(*),sum(initial_hit),sum(p and not s),sum(p and s and not initial_hit),sum(s and not p),sum(not p and not s) from refs where judge=?""",
        [judge],
    ).fetchone()
    assert row[:2] == (300, 7625) and sum(row[2:]) == 7625
    rows.append([judge, *row])
extra = q(
    "select sum(p and not s),sum(p and s),sum(s and not p) from extras"
).fetchone()
rows.append(["additional", 300, None, None, *extra, None])
with (here / "overlap.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(
        [
            "positions",
            "questions",
            "reference_size",
            "initial",
            "private_only",
            "both_new",
            "sharing_only",
            "neither",
        ]
    )
    w.writerows(rows)
print(rows)


q(
    """create view classifications as select question_id,reference_id,judge,
 case when initial_hit then 'initial' when p and s then 'both' when p then 'private' when s then 'sharing' else 'neither' end as category from refs"""
)
matrix = q(
    """select g.category,q.category,count(*) from classifications g join classifications q using(question_id,reference_id)
where g.judge='gemma' and q.judge='qwen' group by all order by 1,2"""
).fetchall()
assert sum(x[2] for x in matrix) == 7625
with (here / "judge-overlap.csv").open("w") as f:
    w = csv.writer(f)
    w.writerow(["gemma", "qwen", "positions"])
    w.writerows(matrix)
