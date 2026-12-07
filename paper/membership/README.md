# Why use several agents?

[Does choosing complementary members help?](../selection/) compares both groups before and after exchange.

[Figure 1](../figures) shows how recall changes as we pool more independent answers. [Recall by group size and comparison with one agent](../results#how-much-does-pooling-add).

The [interviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/shared_start/study) give the roles, models and initial answers for 30 questions. The [call records](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/calls/study) and [answer order](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/sequences/study) cover the larger membership comparisons.

Pooling answers tells us what different members contribute before anyone reads a peer's reply. It also gives the society more opportunities to cover a perspective. One agent therefore receives the same role descriptions and answers either in one reply or over several turns.

## Number of members

The balanced sample contains 100 discussions per community. Each question has three assignments of roles and answer order. We pool the first 1, 2, 4, 8 and 16 answers within each assignment, then average within question. Larger pools include the smaller ones. Recall can only rise or stay constant. The size of the gain and the comparison with one agent are empirical.

With Gemma generating and judging the answers, mean recall rises from 5.3% for one member to 15.3% for sixteen. [All sizes and both judges](../results#how-much-does-pooling-add).

## Choice of members

- Profiles vary one detail at a time. Members receive a role, a role and name, or both with a standpoint brief.
- The family comparison keeps the roles fixed. Eight members use Gemma, Qwen, or four of each.
- Selection starts with 32 private interviews. Eight members enter the exchange, four per family. Random selection provides the baseline. Individual ranking favors answers with more distinct words. Complementary selection favors words absent from the answers chosen so far. Both rules use words of at least five letters. Neither sees the human reference.

The vocabulary rule selected different wording yet recovered fewer reference perspectives than individual ranking under both judges. This comparison tests one way of choosing members.

## Choosing eight members

In a separate comparison on the 300 controlled discussions, four members per family receive general roles and four receive roles derived from the question. Each lists up to eight perspectives. They see only the question and their instructions. Both judges assess every answer against every reference perspective. Unclear and invalid decisions receive zero.

We ask a model to rank the sixteen interviews by the perspectives each adds to those already chosen. We retain the first four per family. Only the retained answers count. All methods have access to the same interviews. Ranking adds about 4,724 tokens per discussion.

| Eight retained answers | Gemma recall (%) | Qwen recall (%) |
| --- | ---: | ---: |
| Random, averaged across all 4,900 groups | 19.5 | 23.5 |
| Ranked individually | 20.0 | 24.3 |
| Selected for complementary perspectives | 20.1 | 24.5 |
| Random groups of similar length | 20.1 | 24.3 |

The selected interviews average 1,727 words, compared with 1,538 for a random group. Among groups within 5% of the selected word count, the gain from selection is 0.0 percentage points under Gemma (95% CI [−0.4, 0.4]) and 0.2 under Qwen (95% CI [−0.2, 0.6]). We added this comparison after inspecting the first 26 discussions.

Looking back, in 296 discussions at least one group retained every perspective each judge credited to the sixteen answers. The same eight members had to suffice for both judges. The model found such a group in 35.3% of discussions, compared with 27.0% for random selection and 33.5% for similar lengths. These percentages use the study weights. This retrospective comparison concerns perspectives already expressed in the interviews.

[Selection instructions](../../prompts/selection/) · [Recalculate](../../code/analysis/interviews.py) · [Decisions](../../dataset/checks/)

[All role briefs](../../prompts/generation/roles.json) · [Interview](../../prompts/generation/interview.txt) · [One agent](../../prompts/generation/individual.txt) · [Instructions](../../prompts/generation/instructions.json) · [Prompt construction](../../dataset/code/messages.py) · [Length and cost](../cost)

`python3 code/analysis/archive.py` reproduces [the comparisons](../../dataset/estimates/comparisons.csv). Filter on `scope=balanced` and `limit=size`, `profiles`, `selection`, `words` or `tokens`. The [records](../../dataset/records/balanced) preserve the actual member IDs and answer order.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
