# Choosing members before discussion

[Results and interpretation](../../paper/selection/) · [Selection code](../../code/analysis/complementary.py)

From the repository root, run `python3 code/analysis/check_selection.py` with NumPy installed. It checks the means and 95% confidence intervals in both tables against the individual discussions.

| Shared interviews | Estimates | Individual discussions |
|---|---|---|
| Original judgments | [Means and intervals](full.csv) | [300 discussions](full-questions.csv) |
| Repeated judgments | [Means and intervals](repeat.csv) | [300 discussions](repeat-questions.csv) |

The groups shared 15,006 interview and reference perspective pairs. Qwen gave each pair the same grade twice. Gemma changed 14 grades, including 11 decisions on full coverage.

We sampled 25 discussions per community and reference size quartile. We use the supplied weights within communities and give each community equal weight. Each of 10,000 resamples draws discussions with replacement within the same community and quartile. All methods stay together. The interval covers the middle 95% of estimates for each comparison separately.

Discussion columns follow `allowance/measure/comparison`.

- `high` and `low` allow 84,000 and 54,000 input and output tokens. `fixed16` allows two replies per member.
- For each judge, `initial` counts full matches in the interviews, `added` counts new full matches and `full` includes both. All three give percentages of the human reference. `inclusive` also credits partial matches. `upper` allows unclear matches.
- `strict` and `common` count additional perspectives with identical and overlapping paraphrase groups, respectively. Both require a shared supporting reply. These counts cover the two token allowances. `tokens` and `replies` give expenditure and reply counts.
- `private` means private revision and `sharing` means discussion. For example, `high/qwen_full/selected_sharing` gives Qwen's recall after discussion among selected members.
- `selection_*` subtracts random from selected. `sharing_*` subtracts private revision from discussion. `interaction` subtracts the latter difference for random members from that for selected members. Differences in recall are percentage points.

[Map records](map.csv) identify each perspective within its discussion. Type `r` denotes a reference perspective and `a` an addition. Turn zero covers the interviews. The symbols mark full matches (`o`), partial matches only (`D`) and additions (`^`). Blank symbols indicate no credited match. The coordinates serve only to display the judgments.
