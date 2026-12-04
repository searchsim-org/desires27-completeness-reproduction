# Instructions used in the comparisons

[Generation](generation/) contains the roles, system message, templates and short instructions. [Prompt construction](../../dataset/code/messages.py) fills the fields from the question, earlier replies and speaker choice. The restricted text edition contains the resulting user messages.

[Matching](judging/match.txt) assigns full, partial, absent or unclear to each answer and reference position. [Independent review](judging/independent.txt) checks full expression on two samples. Its other category combines absence and partial expression.

[Additional positions](additional/) uses four steps. Extraction identifies claims. Grouping joins paraphrases. Screening compares each group with the question, references and interviews. Evidence identifies which replies express the position. [Scoring code](../../paper/scoring/) supplies the numbered inputs.
