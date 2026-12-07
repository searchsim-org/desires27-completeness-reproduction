# How reliable are the judgments?

In the [inflation exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md), a member explains why employers might avoid nominal wage cuts. Gemma credits the perspective that such cuts are rare. Qwen withholds full credit. The reply leaves the frequency implicit.

The [individual judgments](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_positions/study) link perspectives to replies. The [independent reviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/reviews/study) cover selected cases.

Gemma and Qwen score each answer independently. Both also generated answers in parts of the study. We report the estimates separately. The independent checks below use two other models, Sol and Opus. All four sets of decisions are automated.

[When two judges agree](example.md) · [Main prompt](../../prompts/judging/match.txt) · [Independent prompt](../../prompts/judging/independent.txt) · [Parser and batching](../../code/generate/match.py)

## Human judgments

Does the answer express the perspective in full? Agreement counts cases where both judges say yes or both say no. Cohen's κ adjusts for chance agreement. The last column shows how often both judges gave full credit among cases where at least one did.

Two people (A and B) independently assessed 18 passages for six perspectives in six discussions. The sample deliberately includes model disagreements. One person left one passage unclear. All comparisons below use the remaining 17.

| Judges | Cases | Agreement | Cohen's κ | Both full / either full |
| --- | ---: | ---: | ---: | ---: |
| A and B | 17 | 94.1% | 0.64 | 1/2 |
| A and Gemma | 17 | 76.5% | -0.13 | 0/4 |
| A and Qwen | 17 | 82.4% | 0.48 | 2/5 |
| B and Gemma | 17 | 82.4% | -0.09 | 0/3 |
| B and Qwen | 17 | 76.5% | 0.26 | 1/5 |
| Gemma and Qwen | 17 | 58.8% | -0.20 | 0/7 |

The two people agreed on 16 decisions. Both gave full credit once and both withheld it 15 times. When distinguishing full, partial and absent matches, they agreed on 12 of 17 grades (κ = 0.47). These few cases cannot establish which model best matches human judgments across the study.

Both people also checked two additional perspectives. They agreed that the cited passages expressed both in full. Only one person checked for duplicates and flagged one.

[Instructions and sampling](../../prompts/judging/human.md) · [Counts by grade](../../dataset/checks/agreement.json)

## Agreement across complete exchanges

In a separate sample, four models assessed 48 reference perspectives across 12 discussions. Each case pairs one answer with one perspective. Each row excludes cases that either judge left unclear. The human check includes selected disagreements. The exchange check covers every answer for the sampled perspectives. Agreement rates therefore describe different samples.

| Judges | Cases | Agreement | Cohen's κ | Both full / either full |
| --- | ---: | ---: | ---: | ---: |
| Gemma and Opus | 5,633 | 98.9% | 0.48 | 30/94 |
| Gemma and Qwen | 5,660 | 99.2% | 0.08 | 2/46 |
| Gemma and Sol | 5,593 | 97.8% | 0.34 | 33/156 |
| Opus and Qwen | 5,633 | 98.4% | 0.10 | 5/93 |
| Opus and Sol | 5,571 | 98.8% | 0.70 | 79/146 |
| Qwen and Sol | 5,593 | 97.3% | 0.07 | 6/157 |

Gemma and Qwen both withheld full credit in 5,614 cases. This accounts for most of their 99.2% agreement. They both gave full credit in only two cases.

Across the 300 discussions, Gemma credits 82 reference perspectives to discussion alone. Qwen agrees on 11. The [overlap counts](../figures/#do-the-societies-cover-the-same-positions) compare the perspectives recovered at any point in the exchange.

`python3 code/analysis/agreement.py` reproduces both tables from the [passage counts](../../dataset/checks/agreement.json) and [exchange judgments](../../dataset/records/controlled). The passage comparison uses the original judgments. Entries labeled `revised` use different instructions and show three passages together.

## What the judges see

The main judge sees the question, numbered reference perspectives and numbered passages from answers. Method names are hidden. Full credit requires the perspective, including its essential reasons and conditions, within one answer. A partial match captures a substantive part. Agreement with the perspective is unnecessary. Each positive decision identifies a contiguous passage.

Each batch has up to ten answers and twelve perspectives. A checked answer with an omitted perspective receives zero for that perspective. Invalid output triggers a retry and smaller batches. An unresolved pair stays unclear. The parser checks the cited range. Two judges can still agree on a questionable match.

<a name="which-positions-did-the-interviews-already-cover"></a>

## Which perspectives did the interviews already cover?

We sampled 48 of the 1,232 cases where either judge credited a new perspective to peer critique alone or selective consultation alone. Sol found 32 of these perspectives in the interviews. Opus found 26. This sample excludes perspectives both judges missed.

`python3 code/analysis/review.py` reconstructs this comparison and counts unclear judgments separately. In the complete exchanges above, either Sol or Opus gave full credit in 163 cases. The other judge left 17 of these unclear, leaving 146 for comparison.

[Individual decisions](../../dataset/records) · [Sample](../../dataset/estimates/summary.json) · [Counts by stage](../../dataset/estimates/stages.json)

## Uncertainty

For each question we vary unclear decisions over their possible values. The resulting range describes ambiguity in the labels. Resampling whole questions adds uncertainty across discussions. Neither accounts for errors shared by the judges.

The `reconciled` field identifies 64 decisions for which the records use the label from the analysis. For positive labels the [recovery code](../../dataset/code/recover.py) retrieves compatible spans from saved responses. Several spans can support the same label. Their order carries no preference.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
