# Do the findings carry over?

**In the short paper** · [Which findings come from the twelve development discussions](../development/#what-the-comparison-holds-fixed)

Figure 1 uses twelve WildSCOPE discussions. The wider comparison brings in a second collection and another model family.

## Larger comparisons

The [question list](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/questions/study) identifies the collection and sample. The [scores by question](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study) retain each method and judge separately.

| Questions | Models | Comparison |
| --- | --- | --- |
| 1,178 WildSCOPE discussions | Gemma with Qwen, Gemma with DeepSeek | Selective consultation, rotation and one agent from each family |
| 300 balanced WildSCOPE discussions | Gemma and Qwen | Group size, roles, membership and communication |
| 300 controlled WildSCOPE discussions | Gemma and Qwen | Access to later replies |
| 55 OvertonBench questions | Gemma and Qwen | Consultation, rotation, critique and one agent from each family |

The two samples of 300 come from the larger collection and can overlap. The DeepSeek comparison reuses questions. Repeating a question with another family gives a paired comparison.

On WildSCOPE neither judge finds a clear advantage for selective consultation over rotation in new full matches across the full sample. On OvertonBench the intervals also include zero. The reference changes with the collection. One OvertonBench representative can express several claims. The judges agreed on only eight of the 93 representatives that either judge credited in full in the interviews.

The [source notes](../../dataset/) explain the choice of representatives. The [same-question comparison](../results/same-questions.csv), [expenditure](../results/exposure.csv), [family differences](../results/exploratory-family-difference.csv) and [OvertonBench judgments](../results/overton-labels.csv) separate these checks. Absence of a prior-use flag means no recorded use.

`python3 paper/analysis/archive.py` reproduces [the estimates](../results/comparisons.csv). Select the family and compare `all` with `previously-unexamined` where available. [Model instructions](../../prompts/paper/generation/) and [individual records](../../dataset/records/) identify the conditions actually run.
