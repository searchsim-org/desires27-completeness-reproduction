# Instructions used in the comparisons

[Generation](generation/) contains the roles, system message, templates and short instructions. [Prompt construction](../../dataset/code/messages.py) fills the fields from the question, earlier replies and speaker choice. The [exchange records](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/exchanges/study) identify the earlier replies available to each speaker. The tables display Harper’s role as Employee. The prompt files preserve the original wording.

[Matching](judging/match.txt) assigns full, partial, absent or unclear to each answer and reference position. [Independent review](judging/independent.txt) checks full expression on two samples. Its other category combines absence and partial expression.

[Additional positions](additional/) uses four steps. Extraction identifies claims. Grouping joins paraphrases. Screening compares each group with the question, references and interviews. Evidence identifies which replies express the position. [Scoring code](../../paper/scoring/) supplies the numbered inputs.
