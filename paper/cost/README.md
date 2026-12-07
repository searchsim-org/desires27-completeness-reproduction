# How much of the gain comes from generating more text?

At 84,000 tokens, members who read peer replies contribute about eight fewer replies. The [paired estimates](../results#paired-differences) also compare the first sixteen replies from each society.

The [turn counts and token use](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/coverage/study) show how many perspectives each method adds as expenditure increases. The [individual calls](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/calls/study) separate input and output tokens.

Reading another reply costs input tokens. At the same allowance, members who read more may have fewer opportunities to speak. We compare complete replies at several stopping points.

| Comparison | Where counting stops |
| --- | --- |
| Independent answers and one agent | Comparable published word count or total input and output tokens |
| Earlier exchanges | 4,000 or 11,000 follow-up tokens, with the same interview cost added to each method |
| Controlled exchange | 54,000 or 84,000 tokens including all 32 interviews |
| Same expenditure | Smallest realized spend among the compared methods for that question |
| Same number of replies | First 16 replies in the controlled exchange |

A reply that crosses the allowance stays in the generation record. It earns no credit at that allowance. A facilitator's instruction or private critique costs tokens even when only the resulting public reply is scored. Usage covers recorded calls. Token counts vary by tokenizer and do not imply equal prices.

At 84,000 tokens, members with access to later peer replies contributed 29.6 replies on average. Private continuation yielded 37.2. The fixed-turn comparison removes this difference in opportunities and allows expenditure to vary.

[Recorded expenditure](../../dataset/estimates/study-checked.json) · [Paired estimates](../results#paired-differences) · [Earlier stopping rules](../../code/analysis/comparisons.py) · [Controlled stopping rules](../../code/analysis/controlled.py)

`python3 code/analysis/trace.py --limit high` shows cumulative expenditure for one discussion. Compare `--method no-access`. The [controlled records](../../dataset/records/controlled) give each call's input and output counts. The lists under `prefixes` identify the replies credited at each allowance.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)
