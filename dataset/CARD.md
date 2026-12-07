---
pretty_name: Measuring Completeness in Agent Societies
language: [en]
configs:
- config_name: questions
  default: true
  data_files:
  - split: study
    path: "questions/*.jsonl.gz"
- config_name: positions
  data_files:
  - split: study
    path: "positions/*.jsonl.gz"
- config_name: calls
  data_files:
  - split: study
    path: "calls/*.jsonl.gz"
- config_name: sequences
  data_files:
  - split: study
    path: "sequences/*.jsonl.gz"
- config_name: matches
  data_files:
  - split: study
    path: "matches/*.jsonl.gz"
- config_name: evidence
  data_files:
  - split: study
    path: "evidence/*.jsonl.gz"
- config_name: reviews
  data_files:
  - split: study
    path: "reviews/*.jsonl.gz"
- config_name: candidates
  data_files:
  - split: study
    path: "candidates/*.jsonl.gz"
- config_name: groups
  data_files:
  - split: study
    path: "groups/*.jsonl.gz"
- config_name: additional_evidence
  data_files:
  - split: study
    path: "additional_evidence/*.jsonl.gz"
dataset_info:
- config_name: questions
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: source_id
    dtype: string
  - name: question
    dtype: string
  - name: community
    dtype: string
  - name: models
    dtype: {sequence: string}
  - name: prior_use
    dtype: bool
  - name: quartile
    dtype: int64
  - name: weight
    dtype: float64
  - name: reference_size
    dtype: int64
- config_name: positions
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: reference_id
    dtype: string
  - name: text
    dtype: string
- config_name: calls
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: call_id
    dtype: string
  - name: answer_id
    dtype: string
  - name: model
    dtype: string
  - name: served_model
    dtype: string
  - name: role
    dtype: string
  - name: visible_calls
    dtype: {sequence: string}
  - name: system
    dtype: string
  - name: prompt
    dtype: string
  - name: prompt_sha256
    dtype: string
  - name: reply
    dtype: string
  - name: input_tokens
    dtype: int64
  - name: output_tokens
    dtype: int64
  - name: cap
    dtype: int64
  - name: stop
    dtype: string
  - name: words
    dtype: int64
- config_name: sequences
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: design
    dtype: string
  - name: method
    dtype: string
  - name: sequence
    dtype: string
  - name: step
    dtype: int64
  - name: call_id
    dtype: string
- config_name: matches
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: answer_id
    dtype: string
  - name: reference_id
    dtype: string
  - name: gemma
    dtype: string
  - name: qwen
    dtype: string
- config_name: evidence
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: answer_id
    dtype: string
  - name: reference_id
    dtype: string
  - name: judge
    dtype: string
  - name: first
    dtype: int64
  - name: last
    dtype: int64
  - name: quote
    dtype: string
  - name: recovered
    dtype: bool
  - name: alternatives
    dtype: string
- config_name: reviews
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: packet
    dtype: string
  - name: judge
    dtype: string
  - name: answer_id
    dtype: string
  - name: reference_id
    dtype: string
  - name: requirements
    dtype: string
  - name: label
    dtype: string
  - name: quote
    dtype: string
  - name: reason
    dtype: string
- config_name: candidates
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: candidate_id
    dtype: int64
  - name: text
    dtype: string
  - name: extractor
    dtype: string
  - name: answer_id
    dtype: string
- config_name: groups
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: judge
    dtype: string
  - name: representative
    dtype: int64
  - name: candidates
    dtype: {sequence: int64}
  - name: decision
    dtype: string
  - name: nearest
    dtype: string
- config_name: additional_evidence
  features:
  - name: question_id
    dtype: string
  - name: track
    dtype: string
  - name: judge
    dtype: string
  - name: representative
    dtype: int64
  - name: answer_id
    dtype: string
  - name: first
    dtype: int64
  - name: last
    dtype: int64
  - name: passage
    dtype: string
---
# Restricted text archive

This inventory describes the restricted files. The [public tables](https://huggingface.co/datasets/searchsim/agent-society-completeness) include [recall](estimates/recall.csv) and [additional perspectives](estimates/additional.csv).

The collection follows 1,178 WildSCOPE discussions and 55 OvertonBench questions. Each reply links to the perspectives it addresses, the earlier replies the speaker could read and the passages the judges cited. Separate tables cover perspectives proposed beyond the human reference.

**Access.** The complete text archive is restricted. The [public dataset](https://huggingface.co/datasets/searchsim/agent-society-completeness) includes screened questions, reference perspectives, replies and passages alongside the numerical records. See the [release terms](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/TERMS.md).

<a name="follow-a-position"></a>

## Follow a perspective

1. Choose a question and study in `questions`. Keep both `question_id` and `track` in every join. The same question occurs under several conditions.
2. Select a method and sequence in `sequences`. Sort by step. The initial interviews precede the published answers. Setup calls include interviews that members never read.
3. Join each call to `calls` by call ID. Use its answer ID to find the two judgments in `matches`. Reference IDs link to `positions`.
4. For each judge, count a perspective at its first full match. Compare its earlier partial matches with the cited passages in `evidence`. Keep unresolved judgments separate.
5. For perspectives outside the reference, join `groups` to `additional_evidence` by judge and representative. Candidate IDs refer to `candidates`. Count each accepted group once per method with supporting evidence. Restrict replies to the comparison and allowance in the numerical edition.

## Tables

| Table | Rows | One row describes |
| --- | ---: | --- |
| questions | 2,711 | A question within a study, with source ID and sampling fields |
| positions | 58,478 | A reference entry within that study. Across unique questions there are 25,643 entries. |
| calls | 305,843 | A recorded generation, including the reconstructed prompt, visible calls, speaker role, model, reply and token usage |
| sequences | 1,036,041 | A call's place in a method and ordered list. A call may belong to several lists. |
| matches | 4,789,757 | Both judges' decisions for one scored answer and reference entry |
| evidence | 626,414 | One judge's cited passage for a full or partial match |
| reviews | 12,790 | One independent reviewer decision, with a quote where supplied |
| candidates | 152,340 | A proposed additional perspective, its extractor and source answer |
| groups | 118,622 | One judge's grouping and decision, including rejected candidates |
| additional_evidence | 135,887 | A passage that supports a group according to one judge |

Each table contains gzip JSON Lines in batches of up to 75 questions. Filenames align across tables. A missing batch for an optional table means there were no rows. IDs are local to a question and study unless stated otherwise. Candidate IDs repeat across source replies. The nearest field is a source identifier interpreted according to the decision. Segment numbers start at one and include both endpoints. The two scoring tasks use different segment rules. Main matches preserve whitespace when splitting at punctuation or newlines. Additional evidence joins the selected segments with spaces.

The export checks every reconstructed user prompt against its saved hash. In 64 cases a cached grade differed from the grade analyzed. The numerical edition flags all 64. For positive matches, recovered evidence lists compatible ranges from saved responses. Compatibility alone cannot identify which passage the original analysis used.

## Read a table

```python
import gzip, json
from pathlib import Path

for path in sorted(Path("matches").glob("controlled-*.jsonl.gz")):
    with gzip.open(path, "rt", encoding="utf8") as stream:
        for line in stream:
            row = json.loads(line)
            if row["gemma"] != row["qwen"]:
                print(row["question_id"], row["answer_id"], row["reference_id"])
                break
```

## Scope

The single split contains study observations. Keep all appearances of each question together when making new splits. Repeated calls, candidate groups and judgments are dependent. The controlled sample overlaps the broader study. Automated labels describe what each judge credited. They can share errors. Additional perspectives have no independent guarantee of accuracy or endorsement. No score estimates the proportion of every conceivable perspective on a question.

[WildSCOPE and PluralEval](https://aclanthology.org/2026.acl-long.1957/) provide discussion-based perspectives. [OvertonBench](https://huggingface.co/datasets/elinorpd/overtonbench) supplies voting clusters, each represented here by a participant response. Credit both sources and *Measuring Completeness in Agent Societies*. Retain each source's terms and attribution. No blanket license covers this collection. Do not identify participants.
