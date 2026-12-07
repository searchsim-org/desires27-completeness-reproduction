# How much does repeating an exchange add?

We pool two exchanges of 16 replies each, starting from the same interviews. The table gives the increase in full recall over the first exchange, in percentage points, across 300 discussions. Only confirmed matches count.

| First exchange | Second exchange | Gemma judge | Qwen judge |
| --- | --- | ---: | ---: |
| Private revision | Private revision | 1.5 | 2.6 |
| Private revision | Discussion | 1.5 | 2.2 |
| Discussion | Private revision | 1.7 | 2.8 |
| Discussion | Discussion | 1.4 | 2.1 |

[How members exchange replies](..) · [Judging instructions](../../../prompts/judging/match.txt) · [Counts by discussion](../../../dataset/repeats/fixed16.csv.gz)

Eight members receive the same interviews and take turns in the same order. With private revision, members can consult their own replies. With sharing, they can also read the four most recent replies from other members.

Each of 300 discussions has four exchanges. We run private revision and sharing once, then repeat each from the same interviews and first reply. We combine exchanges only when scoring them. Members never see the other exchange.

| Pair | Original exchange | Repeat |
|---|---|---|
| PP | Private | Private |
| PS | Private | Sharing |
| SP | Sharing | Private |
| SS | Sharing | Sharing |

Each pair receives credit once for every human reference perspective expressed anywhere in its answers. PS minus PP measures the benefit of switching after a private exchange. SP minus SS measures the benefit of switching after sharing. The primary estimate averages these differences. A gain in one direction can offset a loss in the other.

## What if each exchange has the same token allowance?

Each exchange has 84,000 tokens. The difference gives the gain in full recall from choosing private revision over discussion for the second exchange. The 95% confidence intervals account for unclear matches and variation across discussions.

| First exchange | Judge | Difference (percentage points) | 95% CI |
| --- | --- | ---: | ---: |
| Private revision | Gemma | 0.5 | [0.1, 0.9] |
| Private revision | Qwen | 1.1 | [0.4, 2.0] |
| Discussion | Gemma | 0.8 | [0.3, 1.3] |
| Discussion | Qwen | 1.4 | [0.6, 2.4] |

[Counts at 84,000 tokens](../../../dataset/repeats/high.csv.gz). The two attempts use about 148,000 tokens together when we count the common start once. In the code, the private-first rows reverse the sign of `PS_minus_PP`. The sharing-first rows use `SP_minus_SS` directly.

## Reproduce the estimates

`python3 code/analysis/repeats.py` prints recall, paired differences, confidence intervals and mean token use. Use `estimate` for the tables above. The `bounds` field allows unclear matches to count either way. NumPy is the only dependency. The compressed CSV files contain counts for each discussion. No model access is needed.

- `fixed16` allows 16 replies in each exchange, including the common first reply.
- `matched` retains complete replies up to the lowest expenditure across the four 16-reply exchanges in a discussion.
- `high` allows 84,000 tokens per exchange, including interviews.

Gemma and Qwen judge the answers separately. The main measure requires a full match. The second measure also credits partial matches. Perspectives outside the human reference do not enter either measure.

## Read the counts

Each row groups reference perspectives in one discussion with the same pattern of coverage. The `states` column adds the following values for exchanges that cover a perspective.

| Exchange | Value |
|---|---:|
| Original private | 1 |
| Original sharing | 2 |
| Repeat private | 4 |
| Repeat sharing | 8 |

For instance, 5 means both private exchanges covered the perspective and neither sharing exchange did. A perspective covered in the common answers has value 15. A space separates possible values when a judge left a decision unresolved. For example, `1 5` means the original private exchange covered the perspective and the repeat may also have covered it. Each contrast uses the smallest and largest differences consistent with these possibilities. The `count` column gives the number of perspectives. Counts sum to `references` within discussion, comparison, judge and matching rule.

The last six columns give input and output token counts. Each pair pays once for the interviews and common first reply, then for the remaining replies in both exchanges.

## Read the estimates

Recall is a percentage. Differences are percentage points. Each community has equal weight. Within each community, `weight` accounts for sampling by reference size. The intervals resample discussions 10,000 times within each community and size quartile, keeping all exchanges together.

At 16 replies, the primary full-match interval uses 97.5% per judge. The two directional differences use 98.75% each. Both adjustments allow for multiple comparisons. Other intervals use 95% and are descriptive. The intervals include uncertainty from unresolved decisions and sampling. They cannot account for systematic errors shared by the judges.
