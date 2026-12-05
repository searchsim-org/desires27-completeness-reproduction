# Shared exploration with five follow-up turns

The study compares five Qwen responders with one Qwen agent. Both start with the same five independent answers. Each sees short excerpts from its running list of ideas and follows the same rule for exploring aspects that have received less attention. The society assigns a role on each turn. The single agent keeps the same brainstorming role. Both procedures can read earlier contributions.

Fix the question split, model, prompts, turn order, and scoring rule before looking at confirmation results. Both procedures have five follow-up turns and the same output allowance on each turn. Set each thread's budget from the input length. Count the common initial answers and the actual input and output tokens for each procedure.

Count new fully expressed reference positions after the common start. Give each position credit once and require evidence within one contribution. Report full-or-partial recall separately. Average differences across threads and use a 95% interval by resampling threads within communities. Look for a gain of at least two percentage points with a lower bound above zero after accounting for judge disagreement and thread sampling.

Show the judge closely related positions to check that it distinguishes claims that share a topic or stance. Check the scoring rule on blinded cases with known supporting answers and cases with no supporting answers. Require at most 5% false full matches, at least 45% correct full matches, and a false directional difference below two points. Review discoveries unique to each procedure on the development threads before using the 120 WildSCOPE confirmation threads. Keep the 55 OvertonBench questions for a separate transfer test.
