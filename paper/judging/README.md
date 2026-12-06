# How reliable are the judgments?

In the [inflation exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md), a member explains why employers might avoid nominal wage cuts. Gemma credits the position that such cuts are rare. Qwen withholds full credit. The reply leaves the frequency implicit.

The [individual judgments](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_positions/study) link positions to replies. The [independent reviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/reviews/study) cover selected cases.

Gemma and Qwen score each answer independently. Both also generated answers in parts of the study. We report the estimates separately. The independent checks below use two other models, Sol and Opus. All four sets of decisions are automated.

[When two judges agree](example.md) · [Main prompt](../../prompts/judging/match.txt) · [Independent prompt](../../prompts/judging/independent.txt) · [Parser and batching](../../code/generate/match.py)

## Human judgments

Two people independently assessed 18 passages covering six positions in six discussions. The sample includes disagreements between judges. We set aside one unclear decision. The annotators agreed on 12 of 17 grades (Cohen’s κ = 0.47). They agreed on whether to give full credit in 16 cases. Fifteen of these were shared negatives. Qwen recognized the one unanimous full match. Gemma gave partial credit.

Both people also found that two passages expressed the proposed additions in full. Only one assessed duplication and marked one proposal as a duplicate. This check concerns selected passages. It cannot establish how many positions the judges missed across complete exchanges.

[Instructions and sampling](../../prompts/judging/human.md) · [Recalculate agreement](../../code/analysis/agreement.py)

[Pairwise counts](../../dataset/checks/agreement.json) give the decisions for each pair of judges. A and B denote the two people. The revised judges considered three passages together and cited evidence before grading.

## Verbatim matches

We inserted the reference texts as answers and checked each against itself. Mean recall was 79.23% for Gemma and 86.93% for Qwen. For positions with one supporting excerpt, the figures were 74.05% and 83.39%. With several excerpts they were 84.07% and 89.98%. The original procedure can miss literal matches, particularly in the first group. A constant correction would assume the same error rate for paraphrases.

[Recalculate](../../code/analysis/interviews.py) · [Reference groups](../reference/#which-positions-do-members-miss)

## What the judges see

The main judge sees the question, numbered reference positions and numbered passages from answers. Method names are hidden. Full credit requires the position, including its essential reasons and conditions, within one answer. A partial match captures a substantive part. Agreement with the position is unnecessary. Each positive decision identifies a contiguous passage.

Each batch has up to ten answers and twelve positions. A checked answer with an omitted position receives zero for that position. Invalid output triggers a retry and smaller batches. An unresolved pair stays unclear. The parser checks the cited range. Two judges can still agree on a questionable match.

## Two independent checks

| Sample | What it checks | Result |
| --- | --- | --- |
| 12 controlled discussions, four positions per discussion | Agreement across the interviews and later replies | Across 5,660 pairs, Sol and Opus both gave full credit to 79 of the 163 pairs either credited. |
| 48 apparent differences from 46 discussions | Whether a position first appeared after peer critique or selective consultation | Sol found 32 positions already present in the interviews. Opus found 26. |

The second sample comes from 1,232 question–position pairs where either main judge credited a gain to just one method. It cannot estimate misses shared by both judges. Counting agreement over all pairs would give considerable weight to shared negatives.

`python3 code/analysis/review.py` reconstructs both checks. [Individual decisions](../../dataset/records) retain disagreements. [Critique sample](../../dataset/estimates/summary.json) and [stage counts](../../dataset/estimates/stages.json) describe the second check. [Calibration](../../dataset/estimates/calibration.json) and [development replay](../../dataset/estimates/replay.json) refer to separate samples.

## Uncertainty

For each question we vary unclear decisions over their possible values. The resulting range describes ambiguity in the labels. Resampling whole questions adds uncertainty across discussions. Neither accounts for errors shared by the judges.

The export found 64 decisions where a cached label differed from the score used in the analysis. The records retain the analyzed label and flag each case under `reconciled`. For positive labels the [recovery code](../../dataset/code/recover.py) retrieves compatible spans from saved responses. Several spans can support the same label. Their order carries no preference.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
