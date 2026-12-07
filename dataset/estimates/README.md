# Comparing methods

[Recall (%)](recall.csv) · [Additional perspectives per question](additional.csv) · [Results by question and turn](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study)

The first two scores are means over the same questions. The difference is the first minus the second, calculated before rounding. The last two columns give the limits of the 95% confidence interval for that difference.

- **Recall** is a percentage. Differences are percentage points. Full recall counts perspectives expressed in full. Full-or-partial recall also counts those expressed only in part. Unclear matches receive no credit in the estimate.
- **Additional perspectives** are counts per question. A perspective must be relevant, distinct, fully expressed and absent from the reference and the interviews. The two judges can agree on a perspective while grouping its paraphrases differently. The table distinguishes overlapping groups, identical groups and each judge's own count.

Each row compares two methods. The same question may enter several rows. The controlled comparison starts from the same interviews. At 84,000 tokens its recall intervals cover the three comparisons with discussion together for each judge. Other intervals apply to individual comparisons. Recall intervals allow unclear matches to count either way.

The balanced and controlled samples each contain 300 WildSCOPE discussions and overlap. The shared interviews also support comparisons across the larger collection. OvertonBench uses a separate reference. The sample column distinguishes all eligible questions from those with no recorded prior use.

[Reproduce both tables](../../code/analysis/tables.py) · [Unrounded comparisons](comparisons.csv) · [Controlled estimates under Gemma](study-gemma-summary.json) and [Qwen](study-qwen-summary.json)

The unrounded files retain the lowest and highest scores consistent with unclear judgments. These limits describe the effect of changing those judgments. The confidence intervals also account for variation across questions. The `sampling_groups` column counts the groups of questions sampled separately.
