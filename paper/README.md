# Measuring Completeness in Agent Societies

[Figure 1 and the development results in the short paper](development/) cover twelve discussions. The folders below also include the larger comparisons.

| Question | Evidence |
| --- | --- |
| Completeness relative to what? | [Reference positions and cumulative recall](reference/) |
| Why use several agents? | [Group size, roles and member selection](membership/) |
| Is the gain simply due to generating more text? | [Tokens, words and turns](cost/) |
| Does exchanging information itself help? | [Access to peer replies](exchange/) |
| Are the findings specific to one model or dataset? | [Model families and collections](transfer/) |
| Can we trust the measurements? | [Judge agreement and independent checks](judging/) |
| What about relevant positions missing from the reference? | [Additional positions](additional/) |

[Results](results/) · [Individual records](../dataset/) · [Prompts](../prompts/paper/) · [Generation and scoring](scoring/)

The [public dataset](https://huggingface.co/datasets/searchsim/agent-society-completeness) includes [human positions](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/perspectives/study), [agent exchanges](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/exchanges/study) and [positions beyond the reference](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/read_additions/study). The [evaluation code](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md) scores new replies.

## Reproduce the comparisons

Python 3.11 or later and NumPy suffice. Paths start at the repository root. The checks use the saved judgments and make no model calls.

```sh
python3 -m pip install numpy
python3 run.py verify
python3 paper/analysis/trace.py
python3 paper/analysis/archive.py
python3 paper/analysis/controlled.py
python3 paper/analysis/additional.py
python3 paper/analysis/review.py
```

`build/paper/` contains the regenerated comparison table and controlled estimates. The scripts compare them with the saved values. The additional and review commands print their checks. Supplementary tables in [results](results/) also include descriptive summaries outside these numerical checks.

## Read the estimates

[comparisons.csv](results/comparisons.csv) gives the first method minus the second. For recall, differences are percentage points. For additional positions they are counts per question. The lower and upper estimates allow unclear judgments to go either way. The confidence interval also accounts for variation across questions. Empty fields do not apply. Check the paired count before comparing rows.

WildSCOPE gives each community equal weight. The broader analysis averages repeats within question and resamples questions within strata 2,000 times. Its 95% intervals apply to individual comparisons. The controlled analysis weights size strata within communities and uses 10,000 paired resamples. Its main intervals account for the three comparisons with access to later replies within each judge. Agents and turns from the same question stay together.

The [data dictionary](../dataset/) describes sample overlap, missing values and passage numbering. The [field guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/GUIDE.md) explains how to find the corresponding replies and judgments on Hugging Face.
