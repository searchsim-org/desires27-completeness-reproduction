# Measuring completeness in agent societies

How much of the range of human perspectives can a society recover? We compare the positions its members express with those people raised in the same discussion.

[Read one discussion](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) · [Browse the dataset](https://huggingface.co/datasets/searchsim/agent-society-completeness) · [Evaluate your own agents](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md)

## Findings

| Question | Evidence |
| --- | --- |
| [How much do societies recover?](paper/results/#what-does-exchange-add) | Across 300 discussions, the judges credit eight-member societies with about 12–16% of the human reference in full. |
| [Which positions do members miss?](paper/reference/) | Positions represented by a single excerpt are particularly easy to miss. |
| [Why use several agents?](paper/membership/) | Independent answers cover more than one agent considering the same roles over successive turns. Gains diminish with group size. |
| [Can we choose complementary members?](paper/membership/#choosing-eight-members) | Choosing complementary interviews yields little gain over random groups of similar answer length. |
| [Does reading peer replies help?](paper/exchange/) | Members recover different positions. [Repeating private revision](paper/exchange/repeats/) also uncovers overlooked positions. |
| [How much does the allowance matter?](paper/cost/) | Reading peer replies leaves room for fewer replies at the same cost. |
| [Do the findings carry over?](paper/transfer/) | The consultation comparison spans three model families and two collections. |
| [How reliable are the judgments?](paper/judging/) | Two people and independent models checked selected passages. Even verbatim matches can go unrecognized. |
| [Can societies help extend the reference?](paper/additional/) | Members suggest relevant positions missing from the discussion summaries. |

## Reproduction

[Recalculate the results](paper/) · [Run a new comparison](code/generate/) · [Read the prompts](prompts/) · [Inspect an exchange offline](exploration/)

Hugging Face contains the questions, available text and cited passages. The [numerical records](dataset/) retain the full denominators, including positions whose wording we cannot distribute.
