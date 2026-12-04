# The twelve discussions in Figure 1

The short paper reports a development comparison. The [larger studies](../) use different questions, stopping rules and, in some comparisons, different instructions. This folder contains the data behind the paper's numerical examples.

![Positions recovered over 32 replies](positions.png)

## Reproduce the figure and results

```sh
python3 paper/development/check.py
python3 -m pip install matplotlib numpy
python3 paper/development/figure.py
```

The first command uses only the standard library. The second script writes PDF and PNG copies to `build/paper/`. The saved coordinates keep positions aligned across panels. Distances in the map do not determine matches. The [map data](data/positions.json) include projection settings, initial grades and the first turn at the highest new grade. Triangles precede the independent review.

[All twelve methods](data/results.csv) · [Recall by turn](data/results.json) · [Turn instructions](../../prompts/paper/development/turns.json) · [Generation](generate.py) · [Role briefs](../../prompts/paper/generation/roles.json) · [Development instructions](../../prompts/paper/development/)

## What the comparison holds fixed

Four discussions come from each community. Eight members start from the same interviews in every method. The first answers count toward recall. Every method then contributes 32 public replies. Private revision retains a member's earlier answers. Sharing recent replies gives the member its latest answer and the four most recent public replies. These conditions change what members can read of their own earlier work as well as what they see from peers. The [controlled comparison](../exchange/) keeps access to their own history fixed.

A full match requires both main judges to credit the same answer. Within a discussion, each reference position counts at most once. We average the twelve discussion recalls. Private revision reaches 21.2% and sharing reaches 17.0%. Mean expenditure, including interviews and coordination, is 44,037 and 56,274 tokens respectively.

## Which positions count?

The 263 reference entries summarize groups of opinions. Both judges linked 83 summaries to the original comments. Showing the extracted opinions alongside those comments raised the count to 116. Both presentations supported 78 of the same summaries. Restricting recall to these entries favors positions that are easier to recognize. The paper keeps all 263.

[Source judgments](data/sources.json) · [Support instructions](../../prompts/paper/development/support.txt) · [Equivalent positions](../../prompts/paper/development/source_check.txt)

## How much do judgments matter?

Sol and Opus agreed on full versus other for 45 of 60 sampled passages. Sampling deliberately included disputed cases. In a separate check they read complete exchanges for 47 sampled positions. Both credited private revision with a larger gain, by 4.2 and 7.5 percentage points respectively.

A further check covers 36 separate discussions and 144 sampled positions. Here the judges agreed on 117 of the 321 pairs either credited in full. They differed on the direction of the gain for seven positions. The average ordering changed with the judge. Estimates remain descriptive.

[Sampled passages](data/passages.json) · [Whole exchanges](data/reviews.json) · [Review instructions](../../prompts/paper/judging/independent.txt)

## What falls outside the reference?

Gemma and Qwen credited 166 additional positions to sharing and 152 to private revision. Opus retained 72 and 62. Sharing led in five discussions and private revision in three. Four tied. One discussion accounts for eight of the ten positions separating them. A bootstrap over discussions within communities gives a mean difference of 0.83 and a 95% interval from −0.17 to 1.92.

[Review decisions](data/additional.json) · [Instructions](../../prompts/paper/development/census.txt) · [Counts by discussion](data/census.json)

## Reading the records

- Each question file contains starting call IDs, ordered replies, charged calls, token counts and individual grades. Reference order is shared with the corresponding discussion in the source file. Grades are absent (0), partial (1), full (2) or unresolved (null). Coordination calls carry cost only.
- In the source file each judge lists equivalent reference indices, starting at zero. Null means a decision was unavailable. The suffixes 0 and 1 identify support judgments without and with extracted opinions.
- Each passage row gives the discussion, sampling group and the Sol and Opus labels. The accepted group covers additional positions and is separate from the 60 matching cases.
- The first 36 review records cover the separate sample. The last twelve cover development. Stage lists index the interviews, sharing and private revision within each record. Position weights account for sampling. Other includes absence and partial expression.
- Each additional row gives discussion, candidate ID, methods containing the witness and the Opus decision. One accepted witness suffices. Candidate IDs in this review are local to this file.
- The [generation script](generate.py) accepts a question file and a fresh output directory using the [model adapter](../scoring/). It runs all twelve methods. New calls can incur charges. The published figure uses saved judgments and requires no model calls.

## Projection and sampling

The map uses BAAI/bge-base-en-v1.5, revision a5beb1e3e68b9ab74eb54cfd186867f64f240e1a. Each distinct text contributes its normalized first-token vector. One t-SNE fit uses cosine distance, PCA initialization, automatic learning rate and perplexity 30. The seed appears in the coordinate file. Identical texts share coordinates. The same location represents a position in every panel.

For the 36-discussion check we selected twelve previously examined questions per community in salted hash order. Four positions per question were sampled uniformly. Reviewers saw the interviews and the first eight replies of each method with names and turn order hidden. The twelve-discussion replay uses all 32 turns and the original position sampling weights. The two checks missed the prespecified two-percentage-point agreement criterion. Neither establishes agreement with human annotators.

## Follow one discussion

`python3 paper/development/trace.py 1 recent` prints the first discussion one turn at a time. The same command with `private` follows private revision. Turn zero contains the interviews. Position indices start at zero within the discussion. The cost includes coordination calls before each public reply.
