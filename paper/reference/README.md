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

| Society | Judge | One excerpt | Several excerpts | Difference in points (95% interval) |
| --- | --- | ---: | ---: | ---: |
| Private revision | Gemma | 6.17% | 24.52% | 18.36 [16.60, 20.12] |
| Sharing | Gemma | 5.93% | 24.05% | 18.12 [16.28, 19.90] |
| Private revision | Qwen | 6.77% | 17.99% | 11.22 [9.41, 13.02] |
| Sharing | Qwen | 6.18% | 16.39% | 10.22 [8.46, 11.97] |

Several excerpts can come from one participant. The comparison describes how much of the discussion supports a perspective. It cannot establish how many people share it or whether a model knows it.

## Does seeing the opinions help?

We randomly choose half the perspectives in each discussion and distribute their excerpts among eight members. Members answer independently and then read the first replies before answering again. They see neither the group labels nor the reference summaries. We compare with the same roles answering the question alone.

| Change in full recall, percentage points | Gemma | Qwen |
| --- | ---: | ---: |
| Perspectives whose excerpts members received | +13.42 | +16.52 |
| Remaining perspectives | −0.05 | +1.05 |
| Difference in gains (95% interval) | 13.46 [11.86, 15.06] | 15.46 [13.82, 17.16] |

The gain follows the information supplied. The excerpts come from the same discussions used to build the reference, so this measures reconstruction. Similar views can occur in both halves. Fourteen withheld groups share an identical excerpt with a supplied group.

To limit judging costs we retrieve the two closest replies per perspective and condition by character similarity. Both judges assess the pooled replies, including a third run with all excerpts. Retrieval may favor replies that reuse the wording. Compare gains within this check. The controlled study assesses all eligible replies.

[Recalculate](../../code/analysis/interviews.py) · [Numerical records](../../dataset/checks/) · [Run with new questions](../../code/generate/#interviews-and-source-excerpts)

## Inspect a question

`python3 code/analysis/trace.py` lists the interviews and the next sixteen replies. In this example Gemma credits perspectives 0 and 1 in the interviews. Neither the first reply nor the next fifteen add a full match. Change the judge with `--judge qwen`. The last column identifies the perspectives first expressed in full on each turn.

[Reference construction](../../dataset) · [Matching instructions](../../prompts/judging/match.txt) · [How a reply is scored](../judging/example.md) · [Counts by sample](../../dataset/estimates/input-counts.csv) · [Scoring code](../../code/analysis/comparisons.py)

## Constructing the OvertonBench reference

[overton.py](../../code/analysis/overton.py) reads JSON Lines from standard input. Each source row supplies `question`, `user`, `cluster_kmeans` and `freeresponse`. Restrict the input to the study questions before fitting the vocabulary. The output contains one response per cluster. The script ranks candidates by summed cosine similarity to the other responses in the training subset, using TF–IDF weights. The seeded order of participant IDs determines the training subset. Response hashes break similarity ties.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
