# Which relevant positions fall outside the reference?

[Table 1](../results#counting-additional-positions) gives two counts because judges can agree on a proposal and disagree about which other proposals say the same thing.

The [additional positions](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_additions/study) pair each proposal with a passage from an agent. The same position can appear under several methods or allowances. The [counts by question](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/additional_counts/study) include comparisons with no additions.

A position can address the question without appearing in the sampled human responses. We count it separately if a reply expresses it in full and the interviews did not already contain it. Absence from this reference says nothing about whether someone elsewhere holds the position.

## From replies to distinct positions

1. Pool the eligible replies and hide method names. Two judges [extract positions](../../prompts/additional/extract.txt) independently.
2. Each judge [groups paraphrases](../../prompts/additional/group.txt) in the combined pool and [checks each group](../../prompts/additional/screen.txt) against the question, the reference and the interviews.
3. Each judge [identifies passages](../../prompts/additional/evidence.txt) that express the position in full. A method gets credit once if an eligible reply contains the evidence. Several methods may receive credit for the same position.
4. At the lower allowance, only passages already available count. Repeated mentions add nothing.

For example, an agent attributed low third-party support to overlap between voters' preferences and the major parties' policies. One judge treated this as additional and cited two replies. Those citations support at most one distinct position per method. The judgment concerns relevance and expression. It does not verify the explanation or estimate how many people share it.

## Agreement changes the count

In the broader study the strict count requires both judges to accept the same group, choose the same representative and cite overlapping passages in the same reply. At 11,000 follow-up tokens, selective consultation and rotation contribute 1.63 and 1.24 additional positions per question with Gemma and DeepSeek. With Gemma and Qwen the means are 1.05 and 1.08. This audit includes the two single agents. It excludes critique and OvertonBench.

In the controlled study the judges must cite the same reply. For the common-proposal count we pair as many accepted groups as possible across judges, using each group once. A pair must share at least one proposal. For the stricter count the groups must contain exactly the same proposals. The judges may choose different representatives or passages. At 84,000 tokens the stricter means are 2.13 with access to later peer replies and 2.52 without. Different grouping can exclude genuine additions. Judge-specific counts are much larger. Keep these comparisons separate.

[Pooling code](../../code/generate/pooled.py) · [Broader study](../../code/analysis/archive.py) · [Controlled counts](../../dataset/estimates/study-additional-summary.json) · [Alternative grouping](../../dataset/estimates/study-additional-overlap.json) · [Individual decisions](../../dataset/records)

`python3 code/analysis/additional.py` checks both allowances, each judge and both agreement rules in the controlled study. `python3 code/analysis/archive.py` checks [the broader study](../../dataset/estimates/comparisons.csv), where `metric=additional-count`. Counts per 100 reference positions express scale. They never enter recall.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
