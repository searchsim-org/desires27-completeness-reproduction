# Completeness relative to what?

The [reference perspectives](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/perspectives/study) include examples of replies and both judgments. The [comparison by perspective](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_positions/study) shows which methods recovered each perspective and when.

Each question has its own reference. A perspective counts once, on the first turn where a single reply expresses it in full. Dividing the number of such perspectives by the reference size gives cumulative recall. A later omission leaves that count unchanged.

WildSCOPE supplies 25,210 perspectives across 1,178 discussions. OvertonBench contributes 433 representative responses across 55 questions. A representative can contain several claims. The two collections have separate scores.

## What counts

Suppose the reference contains ten perspectives. The interviews express two in full. A later reply develops a third that the interviews mentioned only in part. Recall rises from 20% to 30%. Repeating any of the three adds nothing. A relevant perspective outside the reference enters the [separate count](../additional).

The broader measure credits partial or full expression. Two partial passages in different replies cannot jointly earn full credit. Unclear judgments give lower and upper bounds. A perspective missed by every method stays in the denominator.

<a name="which-positions-do-members-miss"></a>

## Which perspectives do members miss?

In the [inflation discussion](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md), both societies explain why deflation can deepen a recession (perspective 2). Neither judge finds the suggestion to counter deflation through fiscal measures such as tax cuts (perspective 17) in either society at 84,000 tokens. Neither society receives credit for the participant’s historical explanation of why monetary policy came to target deflation (perspective 15). Each of these last two perspectives draws on one excerpt.

An excerpt is a passage from the original discussion used to construct a reference perspective. Of 7,625 perspectives, 3,568 have one excerpt and 4,056 have several. One has no usable excerpt. Several excerpts can come from the same participant.

For each discussion we compute recall separately for the two groups. We then average the discussion scores with the same weights as in the controlled comparison. Only full matches count.

| Method | Judge | One excerpt (%) | Several excerpts (%) | Difference (percentage points) | 95% CI |
| --- | --- | ---: | ---: | ---: | ---: |
| Private revision | Gemma | 6.2 | 24.5 | 18.4 | [16.6, 20.1] |
| Discussion | Gemma | 5.9 | 24.0 | 18.1 | [16.3, 19.9] |
| Private revision | Qwen | 6.8 | 18.0 | 11.2 | [9.4, 13.0] |
| Discussion | Qwen | 6.2 | 16.4 | 10.2 | [8.5, 12.0] |

Several excerpts can come from one participant. The comparison describes how much of the discussion supports a perspective. It cannot establish how many people share it or whether a model knows it.

## Does seeing the opinions help?

We randomly choose half the perspectives in each discussion and distribute their excerpts among eight members. Members answer independently and then read the first replies before answering again. They see neither the group labels nor the reference summaries. We compare with the same roles answering the question alone.

| Judge | Gain with excerpts (percentage points) | Gain for remaining perspectives (percentage points) | Difference (percentage points) | 95% CI |
| --- | ---: | ---: | ---: | ---: |
| Gemma | 13.4 | 0.0 | 13.5 | [11.9, 15.1] |
| Qwen | 16.5 | 1.1 | 15.5 | [13.8, 17.2] |

The gain follows the information supplied. The excerpts come from the same discussions used to build the reference, so this measures reconstruction. Similar views can occur in both halves. Fourteen withheld groups share an identical excerpt with a supplied group.

To limit judging costs we retrieve the two closest replies per perspective and condition by character similarity. Both judges assess the pooled replies, including a third run with all excerpts. Retrieval may favor replies that reuse the wording. Compare gains within this check. The controlled study assesses all eligible replies.

[Recalculate](../../code/analysis/interviews.py) · [Numerical records](../../dataset/checks/) · [Run with new questions](../../code/generate/#interviews-and-source-excerpts)

## Inspect a question

`python3 code/analysis/trace.py` lists the interviews and the next sixteen replies. In this example Gemma credits perspectives 0 and 1 in the interviews. Neither the first reply nor the next fifteen add a full match. Change the judge with `--judge qwen`. The last column identifies the perspectives first expressed in full on each turn.

[Reference construction](../../dataset) · [Matching instructions](../../prompts/judging/match.txt) · [How a reply is scored](../judging/example.md) · [Counts by sample](../../dataset/estimates/input-counts.csv) · [Scoring code](../../code/analysis/comparisons.py)

## Constructing the OvertonBench reference

[overton.py](../../code/analysis/overton.py) reads JSON Lines from standard input. Each source row supplies `question`, `user`, `cluster_kmeans` and `freeresponse`. Restrict the input to the study questions before fitting the vocabulary. The output contains one response per cluster. The script ranks candidates by summed cosine similarity to the other responses in the training subset, using TF–IDF weights. The seeded order of participant IDs determines the training subset. Response hashes break similarity ties.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
