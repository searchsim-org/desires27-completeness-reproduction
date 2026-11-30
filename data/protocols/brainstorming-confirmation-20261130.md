# Independent answers and solo brainstorming

Can ten independent agents recover more perspectives than one agent working from the same ten briefs? The study compares independent answers with two ways of using one agent. In the main comparison, the solo agent sees one brief at a time and can read its earlier answers. In the second, it receives all ten briefs in one request. Each independent agent sees one brief and answers without access to the other answers.

The sample contains 60 new WildSCOPE threads, 20 per community. A fixed hash selects them after excluding the 120 threads used for confirmation, 12 used for development, and two used in the original pilot. The models are Qwen2.5-7B-Instruct and Mistral-7B-Instruct-v0.3. Within each model, all three procedures use the same question and briefs. The reference positions stay out of the generation prompts. Keep the 55 OvertonBench questions for a separate study.

The allowance is 256 output tokens per independent or sequential answer and 2,560 for the single call. Compare the first equally long stretches of visible output in each pair, up to 2,560 visible tokens. Exclude special tokens. Record input and output costs for both the complete runs and the material scored.

Each reference position counts once across the answers. Report fully expressed positions first and include substantive partial matches in a separate result. Check the passages used for full credit. Ask a second judge to review positions credited to only one procedure and a sample that neither procedure fully covered.

Average the model results within each thread, then average across threads. Also report each model separately. Resample threads within communities for the uncertainty interval. The planned threshold is a gain of at least two percentage points and a lower bound above zero after accounting for judge disagreement and variation across threads.
