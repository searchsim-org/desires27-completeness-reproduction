# Questions about missing perspectives

Does using earlier answers to choose the next questions recover more perspectives than a fixed list of questions? The study uses five OvertonBench development questions, two repeats, and Qwen2.5-7B-Instruct. Both procedures begin with the same five independent answers. The five follow-up roles use the same briefs and answer prompt.

In one procedure, a model reads short excerpts from the initial answers and writes one neutral question per role. The other uses five preset open questions. Use the preset questions when the model's output cannot be read as the requested list. Record how often that happens. Keep reference positions and judge decisions out of generation.

Each procedure has an allowance of 3,600 input and output tokens. Charge the initial answers to both procedures and charge the question-writing call where it is used. The fixed list can spend those saved tokens on longer answers. Report actual cost. Also compare against ten standard independent answers.

Count the share of reference positions first fully expressed after the common start. Report partial matches separately and average repetitions within each question. Hide the procedure labels from the first judge. A second judge reviews positions found only by one procedure and a sample of misses. Keep disagreements unresolved. Use the development questions only.
