# Measuring Completeness in Agent Societies

How many of the positions people raised in a discussion appear in the agents’ replies? We count each position once, when a reply first expresses it in full. We count relevant ideas outside the human reference separately.

[Read the inflation exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) to see why two judges disagree about the same reply.

| In the paper | Evidence |
| --- | --- |
| Figure 1. Do several agents cover more than one? | [Group sizes and single-agent comparisons](paper/results/#how-much-does-pooling-add) |
| Table 1. Does reading other members’ replies help? | [Recall, reply counts and additional positions](paper/results/#what-does-exchange-add) |
| Would a second attempt uncover different positions? | [Repeating private revision and sharing](paper/exchange/repeats/) |
| Figure 2. When does each position first appear? | [Maps for ten discussions and figure code](paper/figures/) |
| How much depends on the judge? | [Two independent checks](paper/judging/#two-independent-checks) |
| Does choosing whom to consult help? | [WildSCOPE and OvertonBench](paper/results/#whom-should-a-society-consult) |
| What falls outside the human reference? | [How proposals are grouped and counted](paper/additional/) |

[Reproduce the results](paper/) · [Prompts](prompts/paper/) · [Browse the data](https://huggingface.co/datasets/searchsim/agent-society-completeness) · [Evaluate new replies](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md)

[Earlier experiments](earlier/) · Separate [twelve-discussion pilot](paper/development/).
