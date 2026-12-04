# Why use several agents?

**In the short paper** · [The twelve methods with the same starting interviews](../development/#what-the-comparison-holds-fixed)

Figure 1 compares six methods across the same twelve discussions. The full table includes both single agents and all twelve methods.

## Larger comparisons

The [interviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/shared_start/study) give the roles, models and initial answers for 30 questions. The [call records](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/calls/study) and [answer order](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/sequences/study) cover the larger membership comparisons.

Pooling answers tells us what different members contribute before anyone reads a peer's reply. It also gives the society more opportunities to cover a position. One agent therefore receives the same role descriptions and answers either in one reply or over several turns.

## Number of members

The balanced sample contains 100 discussions per community. Each question has three assignments of roles and answer order. We pool the first 1, 2, 4, 8 and 16 answers within each assignment, then average within question. Larger pools include the smaller ones. Recall can only rise or stay constant. The size of the gain and the comparison with one agent are empirical.

For example, Gemma as judge credits 5.30–5.31% of positions to one independent Gemma answer and 15.29–15.35% to sixteen. The ranges allow for unclear matches. [All sizes and both judges](../results/#how-much-does-pooling-add).

## Choice of members

- Profiles vary one detail at a time. Members receive a role, a role and name, or both with a standpoint brief.
- The family comparison keeps the roles fixed. Eight members use Gemma, Qwen, or four of each.
- Selection starts with 32 private interviews. Eight members enter the exchange, four per family. Random selection provides the baseline. Individual ranking favors answers with more distinct words. Complementary selection favors words absent from the answers chosen so far. Both rules use words of at least five letters. Neither sees the human reference.

The vocabulary rule selected different wording yet recovered fewer reference positions than individual ranking under both judges. This comparison tests one way of choosing members.

[All role briefs](../../prompts/paper/generation/roles.json) · [Interview](../../prompts/paper/generation/interview.txt) · [One agent](../../prompts/paper/generation/individual.txt) · [Instructions](../../prompts/paper/generation/instructions.json) · [Prompt construction](../../dataset/code/messages.py) · [Length and cost](../cost/)

`python3 paper/analysis/archive.py` reproduces [the comparisons](../results/comparisons.csv). Filter on `scope=balanced` and `limit=size`, `profiles`, `selection`, `words` or `tokens`. The [records](../../dataset/records/balanced/) preserve the actual member IDs and answer order.
