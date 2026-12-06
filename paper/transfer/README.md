# Do the findings carry over?

The [consultation results](../results#whom-should-a-society-consult) compare two model pairings on WildSCOPE and repeat the Gemma–Qwen comparison on OvertonBench.

The [question list](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/questions/study) identifies the collection and sample. The [scores by question](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study) retain each method and judge separately.

| Questions | Models | Comparison |
| --- | --- | --- |
| 1,178 WildSCOPE discussions | Gemma with Qwen, Gemma with DeepSeek | Selective consultation, rotation and one agent from each family |
| 300 balanced WildSCOPE discussions | Gemma and Qwen | Group size, roles, membership and communication |
| 300 controlled WildSCOPE discussions | Gemma and Qwen | Access to later replies |
| 55 OvertonBench questions | Gemma and Qwen | Consultation, rotation, critique and one agent from each family |

The two samples of 300 come from the larger collection and can overlap. The DeepSeek comparison reuses questions. Repeating a question with another family gives a paired comparison.

On WildSCOPE neither judge finds a clear advantage for selective consultation over rotation in new full matches across the full sample. On OvertonBench the intervals also include zero. The reference changes with the collection. One OvertonBench representative can express several claims. The judges agreed on only eight of the 93 representatives that either judge credited in full in the interviews.

The [source notes](../../dataset) explain the choice of representatives. The [same-question comparison](../../dataset/estimates/same-questions.csv), [expenditure](../../dataset/estimates/exposure.csv), [family differences](../../dataset/estimates/exploratory-family-difference.csv) and [OvertonBench judgments](../../dataset/estimates/overton-labels.csv) separate these checks. Absence of a prior-use flag means no recorded use.

`python3 code/analysis/archive.py` reproduces [the estimates](../../dataset/estimates/comparisons.csv). Select the family and compare `all` with `previously-unexamined` where available. [Model instructions](../../prompts/generation) and [individual records](../../dataset/records) identify the conditions actually run.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
