# Reproduce the paper

[Reported numbers](results/) · [Figures](figures/) · [Prompts](../prompts/paper/) · [Record fields](../dataset/) · [Run new experiments](scoring/)

The repository includes the scored records. Run the commands below from the repository root with Python 3.11 or later. No model key or separate data download is needed. For readable replies and cited passages, use the [Hugging Face tables](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/GUIDE.md).

## Check the inflation example

Open [reply 2 in the inflation exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md). The member explains how real pay can fall while nominal wages stay fixed. Does that establish that nominal wage cuts are rare?

```sh
python3 paper/analysis/inspect_case.py --track controlled --id e837b19ee97b --position 28 --answer access-0002
```

Gemma gives full credit (`[2, 1, 1]`). Qwen gives partial credit (`[1, 4, 5]`). The first number is the grade. The other two identify the first and last cited segments. Compare the [matching instructions](../prompts/paper/judging/match.txt) with [a case where both judges give full credit](judging/example.md).

## Follow the same discussion

```sh
python3 paper/analysis/trace.py --id e837b19ee97b --judge gemma
python3 paper/analysis/trace.py --id e837b19ee97b --judge qwen
```

Row zero gives the interviews. At turn two, Gemma adds position 28 and reaches six full matches. Qwen stays at two. Add `--method no-access` for private revision or `--limit high` for the 84,000-token allowance in Table 1. See [how recall is counted](reference/) and [which replies each member sees](exchange/).

## Check the estimates

Install NumPy with `python3 -m pip install numpy`. Each command reads the local records and checks estimates against saved results.

| Result | Run | Where to look |
| --- | --- | --- |
| Figure 1 and member selection | `python3 paper/analysis/archive.py` | [Pool sizes and gains over one agent](results/#how-much-does-pooling-add), [roles and selection](membership/) |
| Table 1, replies and recall | `python3 paper/analysis/controlled.py` | [Means](results/#what-does-exchange-add), [paired intervals](results/#paired-differences), [other stopping rules](cost/) |
| Repeating each exchange | `python3 paper/exchange/repeats/reconstruct.py` | [Second attempts](exchange/repeats/) |
| Table 1, both counts of additional positions | `python3 paper/analysis/additional.py` | [Common proposals and identical groups](results/#counting-additional-positions) |
| Figure 2 | [Figure commands](figures/) | [Which replies qualify](exchange/) and [how additions are grouped](additional/) |
| Independent judgments | `python3 paper/analysis/review.py` | [Samples and agreement counts](judging/#two-independent-checks) |
| Consultation across models and collections | Same `archive.py` command as Figure 1 | [Samples](transfer/), [recall](results/#whom-should-a-society-consult) and [additions](results/#positions-beyond-the-reference) |

The archive and controlled scripts write regenerated estimates to `build/paper/`. The other two analysis scripts print their checks. Some supplementary summaries have no automatic comparison. The [pilot](development/) has separate data and checks.

## Read the estimates

[comparisons.csv](results/comparisons.csv) gives the first method minus the second. For recall, differences are percentage points. For additional positions they are counts per question. The lower and upper estimates allow unclear judgments to go either way. The confidence interval also accounts for variation across questions. Empty fields do not apply. Check the paired count before comparing rows.

WildSCOPE gives each community equal weight. The broader analysis averages repeats within question and resamples questions within strata 2,000 times. Its 95% intervals apply to individual comparisons. The controlled analysis weights size strata within communities and uses 10,000 paired resamples. Its main intervals account for the three comparisons with access to later replies within each judge. Agents and turns from the same question stay together.

The [data dictionary](../dataset/) describes sample overlap, missing values and passage numbering. The [field guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/GUIDE.md) explains how to find the corresponding replies and judgments on Hugging Face.
