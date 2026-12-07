<a name="which-positions-do-agent-societies-recover"></a>

# Which perspectives do agent societies recover?

[Recall by method](estimates/recall.csv) · [Additional perspectives](estimates/additional.csv) · [Reading the estimates](estimates/)

Each record follows one question through one study. It identifies the members, their replies, what they could read, the tokens each call used and the judgments on each scored answer. The same question can occur in several studies.

Three questions motivate the collection.

- Which human perspectives does each method recover, and when?
- When one member expresses only part of a perspective, does a later reply express it in full?
- Which additional perspectives do the methods contribute beyond the human reference?

[Saved judgments](records/) · [Estimates](estimates/) · [Membership and judging checks](checks/) · [Repeated exchanges](repeats/) · [Map coordinates](maps/)

## Contents

| Unit | Count |
| --- | ---: |
| Distinct questions | 1,233 |
| Reference entries across distinct questions | 25,643 |
| Question and study combinations | 2,711 |
| Generation call records, including reused interviews | 305,843 |
| Answer–reference pairs with two main judgments | 4,789,757 |
| Passages cited by the main judges | 626,414 |
| Independent review decisions on individual pairs | 12,790 |

A call can appear in several comparisons. A reused interview can appear in several records. The counts describe the released studies. They exclude development runs and do not measure unique API requests.

<a name="read-the-positions-and-replies"></a>

## Read the perspectives and replies

On Hugging Face, `reference_position` and `additional_position` contain the wording of reference and additional perspectives, respectively.

[Hugging Face](https://huggingface.co/datasets/searchsim/agent-society-completeness) includes the wording of 15,967 reference entries across 702 questions. The [inflation example](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) follows one discussion from the interviews through sixteen replies.

| Question | Public tables |
| --- | --- |
| What did people express? | [Reference perspectives](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/perspectives/study) |
| What did each member read and say? | [Exchanges](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/exchanges/study) |
| Which perspectives did a method recover or miss? | [Judgments by perspective](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_positions/study) |
| What did members add beyond the reference? | [Additional perspectives and supporting passages](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_additions/study) |

The [records here](records) cover all six samples, including entries whose text we withhold. A blank passage says nothing about whether the reply expressed the perspective. Use all reference entries when calculating recall. The [field guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/GUIDE.md) describes the tables. The [source terms](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/TERMS.md) explain which text we release. The [full archive description](CARD.md) and [inventory](manifest.json) document the restricted files.

## Evaluate another society

The [266 questions](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/task_questions/study) have complete [human references](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/task_references/study). Keep the references hidden from the agents. For 30 questions, the [eight interviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/shared_start/study) let you vary communication while holding the starting answers fixed. Compare with the controlled study in [scores by turn](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/task_baselines/study). The [evaluation guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md) includes the scorer and input format.

## Sources and sampling

[WildSCOPE](https://github.com/GaganVM/ACL26-PluralEval) supplies 25,210 perspectives across 1,178 discussions in three communities. Perspectives come from the discussion. Their frequency carries no weight in recall. See [PluralEval](https://aclanthology.org/2026.acl-long.1957/).

[OvertonBench](https://huggingface.co/datasets/elinorpd/overtonbench) supplies 55 questions. We use one representative participant response per voting cluster, giving 433 references. Within each cluster we order participants by a seeded hash and reserve roughly two thirds for choosing the representative. The response most central to that subset under the study's text similarity measure represents the cluster. A response may contain several perspectives. Treat the resulting recall separately.

| Folder in records | Questions | What varies |
| --- | ---: | --- |
| balanced | 300 | Group size, roles, selection, exchange, one agent |
| gateway-supplement | 878 | Remaining Gemma–Qwen comparisons |
| deepseek-balanced | 300 | Gemma–DeepSeek on the balanced questions |
| deepseek-remainder | 878 | Gemma–DeepSeek on the remaining questions |
| controlled | 300 | Access to later replies on a second sample drawn from the same collection |
| overton | 55 | Gemma–Qwen with voting-cluster representatives |

The balanced sample has 100 questions per community. The controlled sample has 25 per community and reference-size quartile. Both contain questions in the broader study. Keep every occurrence of a question in the same split when developing a new method. The collection has no independent test split for methods tuned on these results.

## Read one record

Each gzip file contains one JSON object per line. Python's standard library suffices.

```python
import gzip, json
from pathlib import Path

path = next(Path("dataset/records/controlled").glob("*.jsonl.gz"))
with gzip.open(path, "rt", encoding="utf8") as stream:
    row = json.loads(next(stream))
method = row["methods"]["followups"]["access"]
for key in method["prefixes"]["fixed16"]:
    call = row["calls"][key]
    print(key, row["judgments"]["gemma"][call["answer"]])
```

[Trace one exchange](../code/analysis/trace.py) counts each perspective once. [Sample counts](records/counts.json) include the number of scored answers and reconciled decisions.

## Record fields

| Field | Meaning |
| --- | --- |
| track, id, order | Sample, SHA-256 of the source question ID, order used for resampling. Join on track and id. |
| community, models, prior_use, quartile, weight | Source, generator families, recorded prior exposure, reference size group and sampling weight where applicable. Null means unavailable. |
| references | Perspective IDs within this question. All enter the denominator. |
| methods | Ordered call IDs for independent answers, profiles and follow-ups. Initial answers count toward coverage. Setup includes all interviews charged. Only published answers earn credit after the start. Prefixes give complete replies through each controlled stopping point. |
| calls | Call ID to answer ID, requested model, cap, stop reason, input and output tokens, words and, where recorded, speaker and visible calls. Interview IDs end in the zero-based [role index](../prompts/generation/roles.json). |
| judgments | Judge → answer ID → reference ID → decision. Within a scored answer, omitted perspectives are absent. A missing answer is unscored. 1 means partial and 2 full, followed by inclusive one-based passage bounds. A null grade is unresolved. |
| reviews | Independent decisions by packet, judge and reference. Full, unclear and other partition the answers reviewed. Other includes partial and absent. |
| additional | Extracted candidate IDs, source replies, groups, decisions and supporting ranges by judge. Membership lists identify eligible replies by allowance in the broader study. The controlled study uses prefixes. Null means no audit. |
| reconciled | Differences between a cached grade and the analyzed grade. Each entry identifies the analyzed pair and any compatible positive spans retrieved from the original responses. |

For the main judgments, [segments](../code/generate/match.py) retain punctuation and whitespace. For additional perspectives, [segments](../code/generate/audit.py) split at sentence boundaries and newlines. The two numbering schemes apply within a reply. In the broader study, identical answer text shares an answer ID within the question. The controlled study uses call IDs as answer IDs.

## Interpretation and reuse

The reference bounds what recall can measure. The judges may miss paraphrases, credit weak matches or disagree about the starting answers. Keep their decisions separate. Additional perspectives have automated assessments of relevance, distinctness and expression. They have no independent guarantee of factual accuracy or human endorsement.

Credit the original collections and *Measuring Completeness in Agent Societies*. Source terms continue to apply. Redistribution of text requires a separate check of permissions, attribution and identifying details. Avoid attempts to identify participants.
