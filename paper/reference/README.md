# Completeness relative to what?

**In the short paper** · [How merging equivalent summaries and checking the original comments changes recall](../development/#which-positions-count)

The eight interviews recovered 12.9% of the reference. Merging five pairs of equivalent positions raised this to 13.3%.

## Larger comparisons

The [reference positions](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/perspectives/study) include examples of replies and both judgments. The [comparison by position](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_positions/study) shows which methods recovered each position and when.

Each question has its own reference. A position counts once, on the first turn where a single reply expresses it in full. Dividing the number of such positions by the reference size gives cumulative recall. A later omission leaves that count unchanged.

WildSCOPE supplies 25,210 positions across 1,178 discussions. OvertonBench contributes 433 representative responses across 55 questions. A representative can contain several claims. The two collections have separate scores.

## What counts

Suppose the reference contains ten positions. The interviews express two in full. A later reply develops a third that the interviews mentioned only in part. Recall rises from 20% to 30%. Repeating any of the three adds nothing. A relevant position outside the reference enters the [separate count](../additional/).

The broader measure credits partial or full expression. Two partial passages in different replies cannot jointly earn full credit. Unclear judgments give lower and upper bounds. A position missed by every method stays in the denominator.

## Inspect a question

`python3 paper/analysis/trace.py` lists the interviews and the next sixteen replies. In this example Gemma credits positions 0 and 1 in the interviews. Neither the first reply nor the next fifteen add a full match. Change the judge with `--judge qwen`. The last column identifies the positions first expressed in full on each turn.

[Reference construction](../../dataset/) · [Matching instructions](../../prompts/paper/judging/match.txt) · [How a reply is scored](../judging/example.md) · [Counts by sample](../results/input-counts.csv) · [Scoring code](../analysis/comparisons.py)

## Constructing the OvertonBench reference

[overton.py](overton.py) reads JSON Lines from standard input. Each source row supplies `question`, `user`, `cluster_kmeans` and `freeresponse`. Restrict the input to the study questions before fitting the vocabulary. The output contains one response per cluster. The script ranks candidates by summed cosine similarity to the other responses in the training subset, using TF–IDF weights. The seeded order of participant IDs determines the training subset. Response hashes break similarity ties.
