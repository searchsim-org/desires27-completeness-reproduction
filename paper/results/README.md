# Results

[Group size](#how-much-does-pooling-add) · [One agent](#could-one-agent-cover-as-much) · [Discussion](#what-does-exchange-add) · [Paired differences](#paired-differences) · [Additional perspectives](#counting-additional-perspectives) · [Consultation](#whom-should-a-society-consult)

**Recall (%)** is the share of reference perspectives expressed in full in at least one answer. We average over questions and give each WildSCOPE community equal weight. Each judge gets a separate score. Unclear matches receive no credit.

We calculate differences in recall in **percentage points** before rounding. The 95% confidence intervals (CI) for recall account for variation across questions and allow unclear matches to count either way.

[Download recall](../../dataset/estimates/recall.csv) · [Download additional counts](../../dataset/estimates/additional.csv) · [Column definitions](../../dataset/estimates/)

## How much does pooling add?

Figure 1 shows mean recall (%) as we pool more independent answers across 300 WildSCOPE discussions. The columns give the number of members.

| Model | Judge | 1 | 2 | 4 | 8 | 16 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Gemma | Gemma | 5.3 | 7.6 | 9.9 | 12.5 | 15.3 |
| Gemma | Qwen | 1.8 | 3.0 | 4.9 | 7.2 | 10.6 |
| Qwen | Gemma | 4.9 | 7.0 | 10.0 | 12.9 | 15.7 |
| Qwen | Qwen | 1.7 | 3.0 | 5.0 | 7.6 | 11.4 |

[Figure and underlying estimates](../figures) · [Choosing members](../membership)

### Could one agent cover as much?

On the questions in Figure 1, one agent receives all 16 roles. It sees no interviews. The single agents in Table 1 start from eight interviews on a second sample. At comparable token use, a single long reply costs about as much as three independent answers. Answering across turns costs about as much as sixteen. Positive differences favor pooling.

| Model | Judge | One agent | Pooled recall (%) | One agent (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Gemma | Gemma | Several replies | 15.3 | 7.3 | 8.0 | [7.0, 8.9] |
| Gemma | Qwen | Several replies | 10.6 | 4.1 | 6.4 | [4.7, 9.1] |
| Gemma | Gemma | One reply | 8.4 | 7.2 | 1.3 | [0.5, 1.9] |
| Gemma | Qwen | One reply | 3.7 | 1.3 | 2.4 | [1.0, 3.4] |
| Qwen | Gemma | Several replies | 15.7 | 9.2 | 6.5 | [5.7, 7.3] |
| Qwen | Qwen | Several replies | 11.4 | 5.8 | 5.6 | [3.4, 8.4] |
| Qwen | Gemma | One reply | 8.4 | 8.3 | 0.1 | [−0.5, 0.7] |
| Qwen | Qwen | One reply | 4.1 | 1.6 | 2.5 | [1.8, 3.9] |

## What does exchange add?

Table 1 uses a second sample of 300 WildSCOPE discussions. The rows below compare methods starting from the same eight randomly drawn interviews. The [selection comparison](../selection/) gives the other rows of Table 1 and tests whether choosing members changes what discussion adds. The 84,000 tokens include all 32 interviews. In discussion, members can read the four latest peer replies. Under private revision, they can revisit only their own later replies.

Mean full recall (%) includes the interviews and all subsequent replies within the allowance.

| Method | Gemma recall (%) | Qwen recall (%) |
| --- | ---: | ---: |
| Interviews only | 12.7 | 6.6 |
| Private revision | 16.3 | 12.8 |
| Discussion | 15.8 | 11.7 |
| One Gemma agent | 15.5 | 10.6 |
| One Qwen agent | 15.4 | 11.4 |

<details>
<summary>Replies, gain since the interviews and recall including partial matches</summary>

| Method | Judge | Mean replies | Gain (percentage points) | Full or partial recall (%) |
| --- | --- | ---: | ---: | ---: |
| Private revision | Gemma | 37.2 | 3.6 | 21.3 |
| Private revision | Qwen | 37.2 | 6.2 | 39.1 |
| Discussion | Gemma | 29.6 | 3.1 | 20.9 |
| Discussion | Qwen | 29.6 | 5.1 | 37.7 |
| One Gemma agent | Gemma | 22.5 | 2.9 | 20.7 |
| One Gemma agent | Qwen | 22.5 | 4.0 | 36.9 |
| One Qwen agent | Gemma | 21.2 | 2.7 | 20.5 |
| One Qwen agent | Qwen | 21.2 | 4.8 | 35.9 |

</details>

[Which perspectives do members miss?](../reference/#which-positions-do-members-miss) · [Repeating the exchange](../exchange/repeats) · [Agreement with people](../judging/#human-judgments)

## Paired differences

How much does discussion add over private revision or one agent? Positive values favor discussion. At 84,000 tokens, private revision allows more replies. The last comparison gives both societies two replies per member.

| Allowance | Discussion compared with | Judge | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: |
| 84,000 tokens | Private revision | Gemma | −0.5 | [−1.2, 0.3] |
| 84,000 tokens | Private revision | Qwen | −1.1 | [−2.8, 0.6] |
| 84,000 tokens | One Gemma agent | Gemma | 0.2 | [−0.4, 1.0] |
| 84,000 tokens | One Gemma agent | Qwen | 1.1 | [−0.6, 2.9] |
| 84,000 tokens | One Qwen agent | Gemma | 0.4 | [−0.2, 1.2] |
| 84,000 tokens | One Qwen agent | Qwen | 0.3 | [−1.5, 1.9] |
| 16 replies | Private revision | Gemma | 0.0 | [−0.5, 0.5] |
| 16 replies | Private revision | Qwen | −0.2 | [−1.7, 0.9] |

At 84,000 tokens the intervals cover all three comparisons together for each judge. The 16-reply comparison has its own interval.

[Gemma estimates](../../dataset/estimates/study-gemma-summary.json) · [Qwen estimates](../../dataset/estimates/study-qwen-summary.json) · [Token use](../cost)

<a name="counting-additional-positions"></a>

## Counting additional perspectives

We count distinct, relevant perspectives expressed in full beyond the reference and the interviews. Both judges must cite the same reply. The first count requires at least one shared wording. The second requires identical groups. Entries are means per discussion at 84,000 tokens.

| Method | Overlapping groups | Identical groups |
| --- | ---: | ---: |
| Private revision | 12.0 | 2.5 |
| Discussion | 10.4 | 2.1 |
| One Gemma agent | 9.9 | 3.1 |
| One Qwen agent | 8.4 | 2.3 |

Private revision ranks first when groups may overlap. One Gemma agent ranks first when both judges must agree on the entire group.

[Counting rules](../additional) · [Read the perspectives and cited replies](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_additions/study)

## Who takes part and how members communicate

These comparisons use the 300 discussions in Figure 1. We vary the role descriptions and the choice of members in the interviews. The communication comparisons allow 11,000 further tokens. Positive differences favor the first method.

<details>
<summary>Roles and model families</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Gemma roles and names | Gemma roles | Gemma | 13.7 | 13.4 | 0.3 | [−0.4, 1.0] |
| Gemma roles and names | Gemma roles | Qwen | 8.5 | 8.1 | 0.4 | [−1.3, 2.0] |
| Gemma roles, names and standpoints | Gemma roles | Gemma | 12.5 | 13.4 | −0.9 | [−1.6, −0.2] |
| Gemma roles, names and standpoints | Gemma roles | Qwen | 7.6 | 8.1 | −0.5 | [−2.2, 1.8] |
| Gemma roles, names and standpoints | Gemma roles and names | Gemma | 12.5 | 13.7 | −1.2 | [−1.9, −0.5] |
| Gemma roles, names and standpoints | Gemma roles and names | Qwen | 7.6 | 8.5 | −0.9 | [−2.4, 1.4] |
| Mixed families | Gemma roles, names and standpoints | Gemma | 12.8 | 12.5 | 0.3 | [−0.3, 0.8] |
| Mixed families | Gemma roles, names and standpoints | Qwen | 7.6 | 7.6 | 0.0 | [−1.5, 1.3] |
| Mixed families | Qwen roles, names and standpoints | Gemma | 12.8 | 12.8 | −0.1 | [−0.7, 0.5] |
| Mixed families | Qwen roles, names and standpoints | Qwen | 7.6 | 7.5 | 0.1 | [−1.2, 1.5] |
| Qwen roles and names | Qwen roles | Gemma | 13.8 | 14.5 | −0.7 | [−1.7, 0.1] |
| Qwen roles and names | Qwen roles | Qwen | 9.6 | 9.2 | 0.4 | [−1.4, 2.7] |
| Qwen roles, names and standpoints | Qwen roles | Gemma | 12.8 | 14.5 | −1.7 | [−2.6, −0.8] |
| Qwen roles, names and standpoints | Qwen roles | Qwen | 7.5 | 9.2 | −1.7 | [−3.6, 0.3] |
| Qwen roles, names and standpoints | Qwen roles and names | Gemma | 12.8 | 13.8 | −0.9 | [−1.7, −0.1] |
| Qwen roles, names and standpoints | Qwen roles and names | Qwen | 7.5 | 9.6 | −2.1 | [−4.4, −0.2] |

</details>

<details>
<summary>Choosing members from interviews</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Most new words | Largest vocabulary | Gemma | 10.5 | 12.0 | −1.5 | [−2.0, −1.0] |
| Most new words | Largest vocabulary | Qwen | 5.6 | 6.6 | −1.0 | [−1.8, −0.2] |
| Most new words | Random | Gemma | 10.5 | 12.6 | −2.1 | [−2.7, −1.5] |
| Most new words | Random | Qwen | 5.6 | 6.9 | −1.3 | [−2.9, 0.1] |
| Largest vocabulary | Random | Gemma | 12.0 | 12.6 | −0.6 | [−1.2, 0.0] |
| Largest vocabulary | Random | Qwen | 6.6 | 6.9 | −0.3 | [−1.9, 1.2] |

</details>

<details>
<summary>Discussion, facilitation and moderation</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Ordinary discussion (most new words) | Private revision (most new words) | Gemma | 13.0 | 14.1 | −1.1 | [−1.7, −0.5] |
| Ordinary discussion (most new words) | Private revision (most new words) | Qwen | 9.4 | 10.4 | −1.1 | [−2.6, 0.8] |
| Ordinary discussion (largest vocabulary) | Private revision (largest vocabulary) | Gemma | 13.9 | 14.8 | −0.9 | [−1.5, −0.4] |
| Ordinary discussion (largest vocabulary) | Private revision (largest vocabulary) | Qwen | 10.4 | 11.2 | −0.8 | [−2.2, 1.6] |
| Facilitated discussion | Ordinary discussion | Gemma | 14.2 | 14.6 | −0.4 | [−0.9, 0.1] |
| Facilitated discussion | Ordinary discussion | Qwen | 9.9 | 10.2 | −0.3 | [−2.4, 1.6] |
| Gap-directed moderation | Fixed order | Gemma | 14.2 | 14.0 | 0.1 | [−0.3, 0.5] |
| Gap-directed moderation | Fixed order | Qwen | 9.3 | 9.3 | 0.0 | [−1.1, 1.2] |
| Ordinary discussion | Private revision | Gemma | 14.6 | 15.4 | −0.9 | [−1.4, −0.3] |
| Ordinary discussion | Private revision | Qwen | 10.2 | 12.1 | −1.9 | [−3.2, 0.2] |
| Share recent replies | Private revision | Gemma | 15.3 | 15.4 | −0.1 | [−0.6, 0.4] |
| Share recent replies | Private revision | Qwen | 11.4 | 12.1 | −0.7 | [−1.9, 1.0] |

</details>

## Whom should a society consult?

We compare methods at 11,000 further tokens. Both WildSCOPE comparisons cover 1,178 discussions. OvertonBench covers 55 questions. Positive differences favor the first method.

<details>
<summary>WildSCOPE, Gemma and Qwen</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Peer critique | Selective consultation | Gemma | 12.5 | 11.5 | 1.0 | [0.7, 1.3] |
| Peer critique | Selective consultation | Qwen | 8.1 | 6.9 | 1.1 | [0.5, 1.7] |
| Selective consultation | One Gemma agent | Gemma | 11.5 | 12.4 | −0.9 | [−1.1, −0.7] |
| Selective consultation | One Gemma agent | Qwen | 6.9 | 7.7 | −0.8 | [−1.4, −0.2] |
| Selective consultation | One Qwen agent | Gemma | 11.5 | 12.1 | −0.6 | [−0.9, −0.4] |
| Selective consultation | One Qwen agent | Qwen | 6.9 | 8.1 | −1.2 | [−1.8, −0.6] |
| Selective consultation | Fixed rotation | Gemma | 11.5 | 11.6 | −0.1 | [−0.3, 0.0] |
| Selective consultation | Fixed rotation | Qwen | 6.9 | 7.0 | −0.1 | [−0.6, 0.4] |

</details>

<details>
<summary>WildSCOPE, Gemma and DeepSeek</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Selective consultation | One DeepSeek agent | Gemma | 11.2 | 11.5 | −0.3 | [−0.5, −0.1] |
| Selective consultation | One DeepSeek agent | Qwen | 7.3 | 8.1 | −0.9 | [−1.4, −0.3] |
| Selective consultation | One Gemma agent | Gemma | 11.2 | 12.1 | −0.9 | [−1.1, −0.6] |
| Selective consultation | One Gemma agent | Qwen | 7.3 | 8.1 | −0.8 | [−1.3, −0.3] |
| Selective consultation | Fixed rotation | Gemma | 11.2 | 11.3 | −0.1 | [−0.3, 0.0] |
| Selective consultation | Fixed rotation | Qwen | 7.3 | 7.4 | −0.1 | [−0.6, 0.3] |

</details>

<details>
<summary>OvertonBench, Gemma and Qwen</summary>

| First method | Second method | Judge | First recall (%) | Second recall (%) | Difference (percentage points) | 95% CI |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Peer critique | Selective consultation | Gemma | 26.8 | 24.8 | 2.0 | [−0.8, 5.4] |
| Peer critique | Selective consultation | Qwen | 5.1 | 4.6 | 0.5 | [−2.4, 3.0] |
| Selective consultation | One Gemma agent | Gemma | 24.8 | 26.9 | −2.1 | [−5.9, 1.2] |
| Selective consultation | One Gemma agent | Qwen | 4.6 | 6.3 | −1.7 | [−4.9, 0.6] |
| Selective consultation | One Qwen agent | Gemma | 24.8 | 26.1 | −1.3 | [−4.7, 1.9] |
| Selective consultation | One Qwen agent | Qwen | 4.6 | 5.9 | −1.3 | [−5.1, 1.1] |
| Selective consultation | Fixed rotation | Gemma | 24.8 | 26.3 | −1.6 | [−4.1, 0.3] |
| Selective consultation | Fixed rotation | Qwen | 4.6 | 4.6 | 0.0 | [−1.4, 1.3] |

</details>

<a name="positions-beyond-the-reference"></a>

## Perspectives beyond the reference

How many additional perspectives does each method contribute per WildSCOPE discussion? The joint count requires identical groups, the same representative and overlapping passages in the same reply. The difference subtracts fixed rotation from selective consultation.

| Models | Judge | Selective | Rotation | Difference | 95% CI |
| --- | --- | ---: | ---: | ---: | ---: |
| Gemma-DeepSeek | Both | 1.6 | 1.2 | 0.4 | [0.3, 0.5] |
| Gemma-DeepSeek | Gemma | 2.7 | 2.1 | 0.6 | [0.5, 0.7] |
| Gemma-DeepSeek | Qwen | 3.3 | 2.9 | 0.4 | [0.4, 0.5] |
| Gemma-Qwen | Both | 1.0 | 1.1 | 0.0 | [−0.1, 0.0] |
| Gemma-Qwen | Gemma | 1.8 | 1.8 | −0.1 | [−0.2, 0.0] |
| Gemma-Qwen | Qwen | 2.1 | 2.2 | −0.1 | [−0.2, 0.0] |

The difference between model pairings emerged during analysis. Across the 1,032 discussions evaluated afterward, selective consultation gained 0.4 more perspectives over rotation with DeepSeek than with Qwen (95% CI [0.3, 0.5]).

[Paired estimates](../../dataset/estimates/exploratory-family-difference.csv) · [Who spoke](../../dataset/estimates/exploratory-speakers.csv)

## Reproduce the tables

[Commands and data](..) · [Unrounded estimates](../../dataset/estimates/comparisons.csv) · [Scores by turn](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study)

In the unrounded archive, use `a_total_low` and `b_total_low` for confirmed recall. Subtract the second from the first before rounding. The corresponding `_high` columns include unresolved matches. `difference_low` and `difference_high` give the extremes across possible judgments. The 95% confidence limits are `ci_low` and `ci_high`.

For Table 1, use the first value of `bounds.cumulative_full` in each method’s record. For example, the Gemma judge credits discussion with 15.8% and private revision with 16.3%. The paired difference is −0.5 percentage points (95% CI [−1.2, 0.3]).
