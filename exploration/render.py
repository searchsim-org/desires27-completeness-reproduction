import argparse
from html import escape
import json
from pathlib import Path
import re

LABELS = {"full": "Full", "partial": "Partial", "absent": "Absent", "unclear": "Unclear"}
NAMES = {"shared": "Shared replies", "private": "Private replies", "gemma4-31b-it": "One agent · Gemma 4",
         "qwen38-27b": "One agent · Qwen 3.8", "deepseek-flash": "One agent · DeepSeek Flash",
         "original-author": "Original author", "peer": "Same-family peer", "nomination": "Nominated excerpt"}
PAIRINGS = {"gemma-qwen": "Gemma–Qwen", "gemma-deepseek": "Gemma–DeepSeek"}
STYLE = """
:root{color-scheme:light;--ink:#172e37;--muted:#4a6068;--line:#d5e0e2;--paper:#f5f8f8;
--accent:#0f5a60}*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--paper);
font:16px/1.6 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:3rem 1.25rem}
h1,h2,h3{line-height:1.2}h1{font-size:clamp(2rem,4vw,3rem);margin:.3em 0}h2{font-size:1.55rem}
h3{margin-top:1.5rem}a{color:var(--accent);text-underline-offset:.18em}header p{max-width:75ch}
nav ol{padding-left:1.5rem}.example{background:white;border:1px solid var(--line);border-radius:8px;
margin:2rem 0;padding:clamp(1rem,3vw,2rem)}.metadata,small{color:var(--muted)}
details{padding:.45rem 0;border-bottom:1px solid var(--line)}summary{cursor:pointer;font-weight:650}
summary:hover{color:var(--accent)}p.prose{white-space:pre-wrap;overflow-wrap:anywhere;max-width:86ch}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:.75rem;
list-style:none;padding:0}.grid li{padding:.75rem;background:var(--paper);border:1px solid var(--line)}
.table-scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:.92rem;margin:.5rem 0}
th,td{text-align:left;vertical-align:top;border-bottom:1px solid var(--line);padding:.45rem .55rem}
thead th{background:var(--paper)}tbody tr:hover{background:#f1f7f6}
.badge{font-size:.84rem;font-weight:650;padding:.15rem .4rem;border-radius:4px;white-space:nowrap}
.full{background:#dceee4;color:#164e36}.partial{background:#fff0d6;color:#644506}
.absent{background:#edf1f3;color:#465960}.unclear{background:#eee5f5;color:#583771}
blockquote{border-left:3px solid var(--line);padding-left:.8rem;margin:.55em 0;white-space:pre-wrap}
.tools{display:flex;flex-wrap:wrap;gap:.8rem;margin:1rem 0 0}.tools input,.tools select{font:inherit;
border:1px solid #819498;border-radius:4px;padding:.3em .5em;background:white;color:var(--ink)}
:focus-visible{outline:2px solid #0b666d;outline-offset:3px}[hidden]{display:none!important}
"""
SCRIPT = """
for (const article of document.querySelectorAll('.example')) {
  const search = article.querySelector('input[type=search]');
  const filter = article.querySelector('select');
  const rows = [...article.querySelectorAll('[data-coverage]')];
  function update() {
    const term = search.value.trim().toLowerCase();
    for (const row of rows) {
      row.hidden = !row.dataset.position.toLowerCase().includes(term) ||
        (filter.value !== 'all' && row.dataset.coverage !== filter.value);
    }
  }
  search.addEventListener('input', update);
  filter.addEventListener('change', update);
}
"""


def esc(value):
    return escape(str(value), quote=True)


def badge(label):
    return f'<span class="badge {label}">{LABELS[label]}</span>'


def profile_cards(profiles):
    return '<ul class="grid">' + "".join(
        f'<li><strong>{esc(p["name"])} · {esc(p["role"])}</strong><br>{esc(p["standpoint"])}'
        f'<br><small>{esc(p["model"])}</small></li>' for p in profiles) + "</ul>"


def best(keys, answers, reference):
    seen = {answers[key]["judgments"][reference]["label"] for key in keys}
    return next((label for label in ("full", "partial", "unclear") if label in seen), "absent")


def table(head, rows):
    return '<div class="table-scroll"><table><thead><tr>' + "".join(
        f'<th scope="col">{esc(cell)}</th>' for cell in head) + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>"


def label_for_method(method):
    return NAMES.get(method, method)


def answer_blocks(example, ids, method, profiles, upper=None):
    html = []
    for i, key in enumerate(ids, 1):
        a = example["answers"][key]
        if method == "start":
            who = profiles[key]["name"]
        elif method in ("original-author", "peer"):
            target = example["peer_completion_target"]
            who = profiles[target["author" if method == "original-author" else "peer"]]["name"]
        else:
            member = profiles[example["speaker_order"][i - 1]]
            who = member["name"] if method in ("shared", "private") else f'{member["name"]}’s standpoint prompt'
        allowance = "" if upper is None else (
            " · within 11,000 tokens" if key in upper else " · after the 11,000-token allowance")
        html.append(
            f'<details><summary>{i}. {esc(who)} <small> · {esc(a["model"])}{allowance}</small></summary>'
            f'<p class="metadata">{a["input_tokens"]:,} input tokens · {a["output_tokens"]:,} output tokens</p>'
            f'<p class="prose">{esc(a["text"])}</p></details>'
        )
    return "".join(html)


def example_html(example, number, upper):
    profiles = {p["id"]: p for p in example["profiles"]}
    answers = example["answers"]
    arms = [name for name in ("shared", "private", "gemma4-31b-it", "qwen38-27b", "deepseek-flash") if name in example["methods"]]
    groups = {"Common start": example["starting_answers"]}
    groups.update({label_for_method(m): example["methods"][m][str(upper)] for m in arms})
    groups.update({label_for_method(m): example["methods"][m]["all"] for m in ("original-author", "peer")})
    overview, judgments = [], []
    for i, (rid, perspective) in enumerate(example["human_reference"].items(), 1):
        anchor = f"case-{number}-reference-{i}"
        labels = [best(keys, answers, rid) for keys in list(groups.values())[:5]]
        status = "starting" if labels[0] == "full" else "new" if "full" in labels[1:] else "missing"
        overview.append(
            f'<tr data-coverage="{status}" data-position="{esc(perspective)}">'
            f'<td><a href="#{anchor}">{esc(perspective)}</a></td>' +
            "".join(f"<td>{badge(label)}</td>" for label in labels) + "</tr>"
        )
        individual = []
        all_groups = {"Common start": example["starting_answers"]}
        all_groups.update({label_for_method(m): example["methods"][m]["all"] for m in arms + ["original-author", "peer"]})
        for method, keys in all_groups.items():
            for turn, key in enumerate(keys, 1):
                vote = answers[key]["judgments"][rid]
                individual.append(f"<tr><td>{esc(method)}</td><td>{turn}</td><td>{esc(answers[key]['model'])}</td>"
                                  f"<td>{badge(vote['label'])}</td><td>{esc(vote['quote'] or '—')}</td></tr>")
        judgments.append(f'<details id="{anchor}"><summary>{i}. {esc(perspective)}</summary>'
                         + table(("Answers", "Turn", "Model", "Judgment", "Quoted evidence"), individual) + "</details>")
    target = example["peer_completion_target"]
    audited = []
    for case in sorted(example["completion_audit"],
                       key=lambda c: (c["decisions"]["nomination"]["label"] != "partial", c["id"])):
        rows = [f'<tr><td>{esc(label_for_method(label))}</td><td>{badge(vote["label"])}</td>'
                f'<td>{esc(vote["quote"] or "—")}</td></tr>' for label, vote in case["decisions"].items()]
        audited.append(f'<details><summary>{esc(case["target"])}</summary>'
                       + table(("Text reviewed", "Judgment", "Quoted evidence"), rows) + "</details>")
    title = example["question"].split("\n", 1)[0].strip()
    body = example["question"][len(title):].strip()
    overview_head = ("Human reference position", "Common start", *(label_for_method(m) for m in arms))
    transcripts = "".join(f'<details><summary>{esc(label_for_method(m))} · {len(example["methods"][m]["all"])} replies</summary>'
                          + answer_blocks(example, example["methods"][m]["all"], m, profiles,
                                          example["methods"][m].get(str(upper))) + "</details>"
                          for m in arms + ["original-author", "peer"])
    return f'''<article class="example" id="case-{number}">
<p class="metadata">{esc(PAIRINGS[example["track"]])} · {esc(example["community"])} · {esc(example["discussion_id"])}</p>
<h2>{number}. {esc(title)}</h2>
{f'<details><summary>Full question</summary><p class="prose">{esc(body)}</p></details>' if body else ""}
<h3>Who took part</h3>{profile_cards(example["profiles"])}
<p><strong>Speaker order</strong> {esc(" → ".join(profiles[k]["name"] for k in example["speaker_order"]))}</p>
<details><summary>All {len(example["candidate_profiles"])} candidate profiles</summary>{profile_cards(example["candidate_profiles"])}</details>
<h3>Perspectives recovered or missed</h3>
<p>Follow-up columns use replies within the {upper:,}-token allowance. Each cell shows the best match in that column’s replies. Click a position for every individual judgment, including later replies.</p>
<div class="tools"><label>Find a position <input type="search"></label>
<label>Coverage <select><option value="all">All positions</option><option value="missing">No full match anywhere</option>
<option value="new">New full match in follow-ups</option><option value="starting">Full match in common start</option></select></label></div>
{table(overview_head, overview)}
<h3>Transcripts</h3>
<details><summary>Eight starting answers</summary>{answer_blocks(example, example["starting_answers"], "start", profiles)}</details>
{transcripts}
<h3>Peer completion</h3>
<p><strong>Author</strong> {esc(profiles[target["author"]]["name"])} · <strong>Peer</strong> {esc(profiles[target["peer"]]["name"])}</p>
<blockquote>{esc(target["quote"])}</blockquote><p><strong>Open question</strong> {esc(target["open_question"])}</p>
<details><summary>Blinded completion judgments · {len(audited)} reference positions</summary>{''.join(audited)}</details>
<h3>Individual matching judgments</h3>
<p>Each row is one answer judged against the selected reference position. Positive judgments include the exact quoted passage. These are model judgments and can contain errors.</p>
{''.join(judgments)}
<p><a href="#top">Back to examples</a></p></article>'''


def render(data):
    examples = data["examples"]
    upper = data["token_allowances"][1]
    navigation = "".join(f'<li><a href="#case-{i}">{esc(e["question"].splitlines()[0])}</a> <small>· {esc(PAIRINGS[e["track"]])}</small></li>'
                         for i, e in enumerate(examples, 1))
    content = "".join(example_html(e, i, upper) for i, e in enumerate(examples, 1))
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Completeness pilot examples</title><style>{STYLE}</style><main id="top"><header><h1>Completeness pilot examples</h1>
<p>An authored example of the transcripts, coverage table, and individual matching judgments. The question, replies, and labels are illustrative.</p>
<p><a href="examples.json" download>Download the judgments and transcripts as JSON</a></p>
<nav aria-label="Examples"><ol>{navigation}</ol></nav>
<details><summary>Matching instructions used by {esc(data["scoring_model"])}</summary><p class="prose">{esc(data["matching_rubric"])}</p></details></header>
{content}</main><script>{SCRIPT}
document.addEventListener('click', event => {{
  const link = event.target.closest('a[href^="#case-"][href*="-reference-"]');
  if (link) document.querySelector(link.hash).open = true;
}});
</script></html>'''


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    html = render(json.loads(args.data.read_text()))
    html = re.sub(r"[ \t]+(?=\n)", lambda match: "".join(f"&#{ord(c)};" for c in match[0]), html)
    args.output.write_text(html, encoding="utf-8")
