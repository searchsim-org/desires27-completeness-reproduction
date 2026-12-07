# Does choosing complementary members help?

Choosing eight members whose interviews cover different ground changed mean recall by less than half a percentage point, both before and after discussion. We tested one way of identifying complementary answers from their wording.

## How much do the two groups recover?

Mean recall (%) across 300 WildSCOPE discussions at 84,000 tokens. Each judge counts a reference perspective once, as soon as a member expresses it in full. The last two columns include the interviews.

| Judge | Members | Interviews alone | With private revision | With discussion |
|---|---|---:|---:|---:|
| Gemma | Drawn at random | 12.7 | 16.3 | 15.8 |
| Gemma | Selected | 12.9 | 16.5 | 16.1 |
| Qwen | Drawn at random | 6.6 | 12.8 | 11.7 |
| Qwen | Selected | 6.7 | 12.7 | 11.3 |

We interviewed 16 Gemma 4 and 16 Qwen 3.8 candidates per discussion. Each group retained four per family. For selection, we favored answers that together covered the wording of all 32 interviews, giving more weight to passages that few candidates expressed alike. Only the eight retained interviews count toward recall. All 32 count toward token use. Members never saw the human reference.

Within each group, both methods started from the same interviews and first reply and followed the same speaking order. Members could revisit their own replies. In discussion they could also read the four latest peer replies. We chose the selection rule after examining the random groups and ran the two groups on different dates.

[Selection rule](../../code/analysis/complementary.py) · [Roles and instructions](../../prompts/generation/) · [Judging](../judging/) · [One agent](../results/#what-does-exchange-add)

## Does selection change what discussion adds?

For each group we subtract recall after private revision from recall after discussion. We then compare this difference across groups, selected minus random. Positive values favor discussion more under selection. Entries give percentage points and 95% confidence intervals. We calculate differences before rounding.

| Allowance | Gemma | Qwen |
|---|---:|---:|
| 84,000 tokens | 0.0 [−0.6, 0.7] | −0.3 [−1.3, 0.6] |
| 54,000 tokens | 0.1 [−0.5, 0.7] | 0.1 [−0.8, 0.9] |
| Two replies per member | 0.1 [−0.6, 0.7] | −0.2 [−1.1, 0.7] |

Neither judge finds a consistent advantage. When both groups retained an interview, we used its original judgment for both. Substituting the repeated judgment leaves the conclusion unchanged.

## Which perspectives could extend the reference?

We pooled private revision and discussion separately for each group. We counted distinct, relevant perspectives absent from the reference and that group's interviews. Both judges had to agree on the group of paraphrases and cite the same reply.

| Members | Private revision | Discussion |
|---|---:|---:|
| Drawn at random | 5.44 | 4.45 |
| Selected | 5.19 | 4.25 |

Entries are additional perspectives per discussion at 84,000 tokens. Selection changes the difference between discussion and private revision by 0.05 perspectives [−0.32, 0.42]. Allowing overlapping groups of paraphrases gives 0.01 [−0.54, 0.55]. The [comparison with one agent](../results/#counting-additional-perspectives) pools four methods. Including those replies changes which paraphrases the judges group together.

## Which perspectives appear in Figure 2?

Across the ten illustrated discussions, Qwen credits 15 of 337 reference perspectives to the random interviews and 11 to the selected interviews. Private revision adds 18 and 26, respectively. Discussion adds 19 and 18. The larger gain for selected members revising privately in these ten discussions does not carry over to the full sample.

[Recalculate all estimates](../../dataset/selection/) · [Figure coordinates and first matches](../../dataset/selection/map.csv) · [Draw the maps](../figures/) · [Browse human perspectives and replies on Hugging Face](https://huggingface.co/datasets/searchsim/agent-society-completeness)

The [interview-only comparison](../membership/#choosing-eight-members) asks a different question. It tests whether eight members retain what sixteen expressed before anyone exchanges replies.
