# Measuring completeness in agent societies

How much of the range of human perspectives can a society recover? We measure recall against **reference perspectives** drawn from participants’ answers. We count **additional perspectives** separately when members express them in full and they are relevant, distinct and absent from both the reference and the interviews.

[Read one discussion](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) · [Browse the dataset](https://huggingface.co/datasets/searchsim/agent-society-completeness) · [Evaluate your own agents](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md)

[Recall and paired differences](dataset/estimates/recall.csv) · [Additional perspectives](dataset/estimates/additional.csv) · [How to read the tables](dataset/estimates/)

## Findings

| Question | Evidence |
| --- | --- |
| [How much do societies recover?](paper/results/#what-does-exchange-add) | Across 300 discussions, mean recall after discussion is 15.8% under Gemma and 11.7% under Qwen. |
| [Which perspectives do members miss?](paper/reference/) | Perspectives represented by a single excerpt are particularly easy to miss. |
| [Why use several agents?](paper/membership/) | Independent answers cover more than one agent considering the same roles over successive turns. Gains diminish with group size. |
| [Can we choose complementary members?](paper/membership/#choosing-eight-members) | Choosing complementary interviews yields little gain over random groups of similar answer length. |
| [Does choosing complementary members help?](paper/selection/) | Selection changes recall by less than half a percentage point before and after discussion. |
| [Does reading peer replies help?](paper/exchange/) | Members recover different perspectives. [Repeating private revision](paper/exchange/repeats/) also uncovers overlooked perspectives. |
| [How much does the allowance matter?](paper/cost/) | Reading peer replies leaves room for fewer replies at the same cost. |
| [Do the findings carry over?](paper/transfer/) | The consultation comparison spans three model families and two collections. |
| [How reliable are the judgments?](paper/judging/) | Two people and independent models checked selected passages. |
| [Can societies help extend the reference?](paper/additional/) | Members suggest relevant perspectives missing from the discussion summaries. |

## Reproduction

[Recalculate the results](paper/) · [Run a new comparison](code/generate/) · [Read the prompts](prompts/) · [Inspect an exchange offline](exploration/)

Hugging Face contains the questions, available text and cited passages. The [numerical records](dataset/) retain the full denominators, including perspectives whose wording we cannot distribute.
