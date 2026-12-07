# Results

[Figure 1](#how-much-does-pooling-add) · [Table 1](#what-does-exchange-add) · [Figure 2](../figures) · [Consultation](#whom-should-a-society-consult) · [Reproduction commands](..)

Figure 1 and Table 1 each cover 300 discussions. They use [different samples](../transfer). Figure 2 illustrates ten discussions from Table 1.

The [scores by turn](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study) and [counts beyond the reference](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/additional_counts/study) give the individual observations behind the comparisons.

Ranges within estimates allow unresolved judgments to go either way. Confidence intervals also account for variation across discussions. All changes in reference coverage are in percentage points. Additional perspectives are counts per discussion.

[Which perspectives do members miss?](../reference/#which-positions-do-members-miss) · [Choosing eight members](../membership/#choosing-eight-members) · [Human judgments](../judging/#human-judgments)

## How much does pooling add?

Independent answers supply the baseline. Entries show cumulative full recall (%) on the balanced sample of 300 discussions. Larger pools also use more tokens.

| Generator | Judge | 1 | 2 | 4 | 8 | 16 |
|---|---|---|---|---|---|---|
| Gemma | Gemma | 5.30 to 5.31 | 7.62 to 7.64 | 9.93 to 9.98 | 12.51 to 12.56 | 15.29 to 15.35 |
| Gemma | Qwen | 1.76 to 2.05 | 2.96 to 3.30 | 4.89 to 5.39 | 7.15 to 8.14 | 10.55 to 12.15 |
| Qwen | Gemma | 4.85 | 7.00 to 7.03 | 9.95 to 9.99 | 12.90 to 12.93 | 15.72 to 15.79 |
| Qwen | Qwen | 1.70 to 1.94 | 3.01 to 3.59 | 4.99 to 5.83 | 7.63 to 8.82 | 11.41 to 13.06 |

### Could one agent cover as much?

The right half of Figure 1 gives 95% intervals for pooled recall minus single-agent recall, in percentage points. The single agent sees all roles. At comparable token use, one long reply costs about three independent answers. Several replies cost about sixteen.

| Generator | Judge | One reply | Several replies |
| --- | --- | ---: | ---: |
| Gemma | Gemma | 0.54 to 1.86 | 7.03 to 8.88 |
| Gemma | Qwen | 1.03 to 3.41 | 4.66 to 9.08 |
| Qwen | Gemma | −0.48 to 0.69 | 5.74 to 7.25 |
| Qwen | Qwen | 1.82 to 3.88 | 3.42 to 8.40 |

In [comparisons.csv](../../dataset/estimates/comparisons.csv), select `scope=balanced`, `subset=all` and `metric=full`. Use `limit=size` for the curves and `limit=tokens` for the intervals (`ci_low`, `ci_high`). See the [single-agent prompt](../../prompts/generation/individual.txt) and [figure code](../figures).

## What does exchange add?

All four methods start with the same eight interviews. Sharing lets members read the four latest replies from peers. Private revision gives each member only their own later replies. The two single agents each see their own history. The 84,000-token allowance includes the 32 interviews. Each row covers the same 300 WildSCOPE discussions.

| Judge | Method | Replies | Initial recall (%) | Added | Cumulative recall (%) | Full or partial (%) |
|---|---|---|---|---|---|---|
| Gemma | Sharing replies | 29.6 | 12.70 to 12.71 | 3.08 to 3.15 | 15.78 to 15.86 | 20.95 to 20.98 |
| Gemma | Private revision | 37.2 | 12.70 to 12.71 | 3.56 to 3.62 | 16.26 to 16.33 | 21.28 to 21.31 |
| Gemma | One Gemma agent | 22.5 | 12.70 to 12.71 | 2.85 | 15.55 to 15.56 | 20.68 to 20.70 |
| Gemma | One Qwen agent | 21.2 | 12.70 to 12.71 | 2.67 to 2.69 | 15.37 to 15.40 | 20.50 to 20.51 |
| Qwen | Sharing replies | 29.6 | 6.59 to 7.56 | 5.04 to 5.75 | 11.69 to 12.82 | 37.70 to 38.29 |
| Qwen | Private revision | 37.2 | 6.59 to 7.56 | 6.10 to 6.98 | 12.76 to 13.92 | 39.09 to 39.59 |
| Qwen | One Gemma agent | 22.5 | 6.59 to 7.56 | 4.02 to 4.68 | 10.62 to 11.78 | 36.94 to 37.50 |
| Qwen | One Qwen agent | 21.2 | 6.59 to 7.56 | 4.79 to 5.50 | 11.42 to 12.43 | 35.90 to 36.46 |

The saved [Gemma](../../dataset/estimates/study-gemma-summary.json) and [Qwen](../../dataset/estimates/study-qwen-summary.json) estimates use `access` for sharing and `no-access` for private revision. For example, open `comparisons → high/access/no-access`. Under `bounds`, read `cumulative_full` for sharing and `difference_full` for its gain over private revision. Under `intervals`, the same difference includes sampling uncertainty.

<a name="counting-additional-positions"></a>

## Counting additional perspectives

These are the last two columns of Table 1. Each entry is a mean per discussion at 84,000 tokens. Both judges must accept an addition and cite the same reply. The first count allows their groups to share a single wording. The second requires the groups to be identical.

| Method | Overlapping groups | Same grouping |
| --- | ---: | ---: |
| Private revision | 12.02 | 2.52 |
| Sharing replies | 10.40 | 2.13 |
| One Gemma agent | 9.91 | 3.11 |
| One Qwen agent | 8.41 | 2.34 |

Private revision leads under the first rule. One Gemma agent leads under the second. The [counting code](../../code/analysis/additional.py) checks both against the saved estimates for [overlapping groups](../../dataset/estimates/study-additional-overlap.json) and [identical groups](../../dataset/estimates/study-additional-summary.json). [Read an addition and its evidence](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_additions/study).

## Paired differences

Each row subtracts the comparator from sharing. The three comparisons at 84,000 tokens have simultaneous 95% intervals within judge. The 16-reply comparison holds the number of replies fixed.

| Judge | Allowance | Comparator | Difference | 95% interval |
|---|---|---|---|---|
| Gemma | 16 replies | Private revision | -0.01 to 0.04 | -0.49 to 0.54 |
| Gemma | 84,000 tokens | Gemma | 0.23 to 0.30 | -0.41 to 0.97 |
| Gemma | 84,000 tokens | Private revision | -0.54 to -0.41 | -1.17 to 0.26 |
| Gemma | 84,000 tokens | Qwen | 0.38 to 0.48 | -0.23 to 1.16 |
| Qwen | 16 replies | Private revision | -0.96 to 0.21 | -1.70 to 0.86 |
| Qwen | 84,000 tokens | Gemma | 0.38 to 1.73 | -0.60 to 2.87 |
| Qwen | 84,000 tokens | Private revision | -1.90 to -0.43 | -2.84 to 0.60 |
| Qwen | 84,000 tokens | Qwen | -0.42 to 0.94 | -1.45 to 1.92 |

## Who takes part and how members communicate

Each cell gives the 95% interval for the first method minus the second on 300 discussions. Names add to roles. Standpoint briefs add to names. Selection uses vocabulary in the interview answers. Facilitation also changes which replies members can see. These intervals describe individual comparisons.

| Comparison | Gemma judge | Qwen judge |
|---|---|---|
| complementary minus individual | -1.97 to -0.95 | -1.77 to -0.17 |
| complementary minus random | -2.70 to -1.48 | -2.90 to 0.10 |
| complementary / ordinary minus complementary / private | -1.69 to -0.51 | -2.56 to 0.78 |
| Gemma names minus Gemma roles | -0.44 to 1.05 | -1.34 to 2.02 |
| Gemma standpoint briefs minus Gemma roles | -1.63 to -0.21 | -2.23 to 1.85 |
| Gemma standpoint briefs minus Gemma names | -1.94 to -0.51 | -2.41 to 1.42 |
| individual minus random | -1.20 to -0.04 | -1.86 to 1.21 |
| individual / ordinary minus individual / private | -1.47 to -0.42 | -2.20 to 1.61 |
| mixed minus Gemma standpoint briefs | -0.31 to 0.81 | -1.54 to 1.33 |
| mixed minus Qwen standpoint briefs | -0.67 to 0.51 | -1.23 to 1.51 |
| Qwen names minus Qwen roles | -1.67 to 0.11 | -1.43 to 2.69 |
| Qwen standpoint briefs minus Qwen roles | -2.58 to -0.82 | -3.57 to 0.32 |
| Qwen standpoint briefs minus Qwen names | -1.74 to -0.11 | -4.39 to -0.16 |
| Facilitated discussion minus Ordinary discussion | -0.93 to 0.08 | -2.44 to 1.59 |
| Gap-directed moderation minus Fixed order | -0.25 to 0.46 | -1.11 to 1.25 |
| Ordinary discussion minus Private revision | -1.41 to -0.33 | -3.16 to 0.21 |
| Recent replies minus Private revision | -0.64 to 0.42 | -1.85 to 1.00 |

## Whom should a society consult?

Each row subtracts the comparator from the named method at 11,000 follow-up tokens. Peer critiques consume tokens. Only published replies count toward recall. The two WildSCOPE comparisons each cover 1,178 discussions. OvertonBench uses one participant response per voting cluster on 55 questions. Its reference differs from WildSCOPE. Intervals are pointwise.

| Models or dataset | Judge | Method | Comparator | Difference | 95% interval |
|---|---|---|---|---|---|
| Gemma-DeepSeek | Gemma | Selective consultation | DeepSeek | -0.31 to -0.28 | -0.48 to -0.11 |
| Gemma-DeepSeek | Qwen | Selective consultation | DeepSeek | -1.09 to -0.62 | -1.38 to -0.31 |
| Gemma-DeepSeek | Gemma | Selective consultation | Gemma | -0.86 to -0.85 | -1.05 to -0.64 |
| Gemma-DeepSeek | Qwen | Selective consultation | Gemma | -1.03 to -0.56 | -1.32 to -0.29 |
| Gemma-DeepSeek | Gemma | Selective consultation | rotation | -0.13 to -0.12 | -0.27 to 0.02 |
| Gemma-DeepSeek | Qwen | Selective consultation | rotation | -0.34 to 0.10 | -0.57 to 0.33 |
| Gemma-Qwen | Gemma | Peer critique | selective | 0.98 to 1.02 | 0.75 to 1.27 |
| Gemma-Qwen | Qwen | Peer critique | selective | 0.88 to 1.35 | 0.53 to 1.70 |
| Gemma-Qwen | Gemma | Selective consultation | Gemma | -0.93 to -0.90 | -1.15 to -0.68 |
| Gemma-Qwen | Qwen | Selective consultation | Gemma | -1.09 to -0.53 | -1.41 to -0.22 |
| Gemma-Qwen | Gemma | Selective consultation | Qwen | -0.65 to -0.60 | -0.86 to -0.38 |
| Gemma-Qwen | Qwen | Selective consultation | Qwen | -1.44 to -0.95 | -1.78 to -0.62 |
| Gemma-Qwen | Gemma | Selective consultation | rotation | -0.14 to -0.10 | -0.28 to 0.04 |
| Gemma-Qwen | Qwen | Selective consultation | rotation | -0.37 to 0.15 | -0.64 to 0.43 |
| OvertonBench | Gemma | Peer critique | selective | 2.03 | -0.80 to 5.42 |
| OvertonBench | Qwen | Peer critique | selective | 0.48 to 0.62 | -2.40 to 3.04 |
| OvertonBench | Gemma | Selective consultation | Gemma | -2.60 to -2.14 | -5.86 to 1.21 |
| OvertonBench | Qwen | Selective consultation | Gemma | -1.74 | -4.94 to 0.61 |
| OvertonBench | Gemma | Selective consultation | Qwen | -1.31 | -4.73 to 1.94 |
| OvertonBench | Qwen | Selective consultation | Qwen | -1.31 | -5.08 to 1.09 |
| OvertonBench | Gemma | Selective consultation | rotation | -1.56 | -4.07 to 0.29 |
| OvertonBench | Qwen | Selective consultation | rotation | -0.03 | -1.43 to 1.25 |

<a name="positions-beyond-the-reference"></a>

## Perspectives beyond the reference

The judges consider distinct perspectives absent from both the reference and the interviews. The stricter exploratory count requires agreement on grouping and overlapping evidence. These perspectives do not enter recall. Each difference subtracts rotation from selective consultation.

| Models | Judge | Discussions | Selective | Rotation | 95% interval for difference |
|---|---|---|---|---|---|
| Gemma-DeepSeek | Both | 1178 | 1.63 | 1.24 | 0.31 to 0.46 |
| Gemma-DeepSeek | Gemma | 1178 | 2.72 | 2.15 | 0.49 to 0.67 |
| Gemma-DeepSeek | Qwen | 1178 | 3.32 | 2.87 | 0.35 to 0.55 |
| Gemma-Qwen | Both | 1178 | 1.05 | 1.08 | -0.10 to 0.04 |
| Gemma-Qwen | Gemma | 1178 | 1.77 | 1.84 | -0.16 to 0.02 |
| Gemma-Qwen | Qwen | 1178 | 2.08 | 2.17 | -0.19 to 0.01 |

The difference between pairings emerged during analysis. On the 1,032 discussions still awaiting assessment, the gain from selection was 0.43 perspectives larger with DeepSeek than with Qwen (95% interval 0.33 to 0.54). In the [paired estimates](../../dataset/estimates/exploratory-family-difference.csv), select `later-audits`, `11000` and `both-strict-exploratory`. The [speaker counts](../../dataset/estimates/exploratory-speakers.csv) show how often each model contributed.
