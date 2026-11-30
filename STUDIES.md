# Experiment index

The folders below are relative to `pipeline/` unless a path starts with `results/`. The study-specific Slurm files record the original launcher settings. Generation, candidate selection, grading, and analysis are separate steps. The study plans record the original prompts, samples, budgets, model revisions, and matching rules.

| Study | Generation and input preparation | Scoring and analysis |
| --- | --- | --- |
| OvertonBench reference construction | `full-rq-execution-20261105-v1/reference-construction/` prepares statements, ratings, and provenance. `additional-perspectives-20261105/` builds the typed catalogue. | `matching-typed-considerations-v1/`, `graded-matching-20261120/`, and `component-measurement-gate-v2-20261119/` hold the rubric, controls, validators, and sensitivity procedures. |
| Original society experiments | `full-rq-execution-20261105-v1/standard-generation/` runs the fixed population, profile, exchange, and output-allowance conditions. | `full_rq_measurements.py` in the same study root. `results/five-milestones-20261119/` and `results/completeness-preservation-20261118/` contain later analyses of the contributions and final answers. |
| Interviews and roster selection | `interview-design-20261118/run_interviews.py` creates the interview bank. The ranking scripts choose candidates using separate calibration questions. `interview-interaction-20261119/prepare.py` freezes the selected rosters and common starts. | `rq-development-closure-20261119/` counts full matches, re-expression, overlap, and coverage as agents are added. `membership-direct-20261122/` compares coverage-based selection, individual ranking, and balanced random selection. |
| Named roles, standpoint briefs, mixed families, and solo brainstorming | `topic-coverage-20261123/run.py` freezes the ten matched briefs per question and runs the matrix. Its `--shard` identifies one of ten model and question cells. | `measure.py` creates blinded packets and aggregates matches. `analyze_matrix.py` computes paired contrasts. `brainstorming-family-20261124/` handles cross-family archives and visible-word checkpoints. |
| Hosted models | `claude-brainstorming-20261127/`, `deepseek-brainstorming-20261127/`, `gpt-sol-brainstorming-20261127/`, and `gemma-brainstorming-20261127/` contain local source. The archived runs include Sonnet, Opus, Fable, DeepSeek, GPT-6.1-Sol, GPT-6.2-Sol, and Gemma. | Each hosted run has a `measure.py` or shared family scorer. The comparisons use output-token limits where the provider supports them. The visible-word comparisons score the same number of words from the start of each answer set. Adaptive thinking counts under the original Opus and Fable output limit. |
| Discussion, facilitation, and split schedules | `interview-interaction-20261119/run.py` produces shared starts, facilitator questions, updates, and the archive's readouts. `adaptive-exploration-20261123/replay.py` replays split schedules with archived updates. | `topic-coverage-20261123/` pools initial and later contributions. `rq-development-closure-20261119/` provides the binary census. `adaptive-exploration-20261123/aggregate_repair.py` summarizes the adaptive-vs-fixed comparison. |
| Matched-start continuation and shared memory | `matched-start-20261127/`, `shared-memory-20261127/` reuse the same starting answers and vary which histories the agents can read. | Their analysis and audit modules compute discovery beyond the common start. Archived Qwen and Mistral comparisons include reference-ID reconciliation. |
| Compact solo and equal spend | `compact-brainstorming-20261127/`, `compact-budget-extension-20261127/`, and `equal-spend-20261130/` implement short history, gap probes, and budget extension. | Their analysis and audit modules report full and partial matches, total token use, and effects at the realized solo spend. |
| Short probes, gap-directed routing, and WildSCOPE follow-ups | `targeted-exchange-20261127/` and `adaptive-claude-brainstorming-20261127/` run the Sonnet probes. `gap-directed-20261129/` freezes and runs the directed, fixed, and reference-blind controls. | `nli-calibration-20261130/` checks witness scoring. `paired-coverage-confirmation-20261130/` runs the primary matching, witness verification, and independent audit on the 120-thread WildSCOPE replication. |
| Independent agents and solo brainstorming on 60 new questions | `brainstorming-confirmation-20261130/generate.py` draws the new WildSCOPE split and generates independent, sequential, and single-call contributions. | `live.py` prepares blinded paired cases at equal visible-token lengths. `verify_live.py` checks evidence and `audit.py` estimates sensitivity to judge disagreement. The `wildscope` command runs these stages. |

## Inputs and environments

`interview-design-20261118/replay-v3-replications-v1/` contains the question and persona banks for the five-question studies. The topic matrix adds the original full-history and single-call comparators. The archived census under `interview-design-20261118/rq-development-closure-v1/single-case-census-v1/` supplies the inputs for the interview-based accumulation figure and interaction bounds. `data/sources.toml` lists the reference paths for WildSCOPE and ArgKP.

`export-code` restores an archived study's original module names. For scripts deployed separately, `PYTHONPATH` includes the directory that contains `study_prompts.py`, and `COMPLETENESS_PROMPTS` points to the prompt directory. A replay uses the archived source and its recorded hashes. A fresh run records new hashes in its manifest. Older runners require the input layout specified in their Python files. Some Slurm launchers also specify a working directory and log paths.

Open-weight generation uses the cached Qwen and Mistral revisions pinned in each study's generator. The recorded GPU environment used PyTorch 2.14.0, Transformers 5.16.1, Safetensors 0.8.0, and Accelerate 1.14.0. OvertonBench Parquet preparation also needs PyArrow. Hosted generation uses the provider adapters in the study folders. Existing Claude, DeepSeek, and Gemma experiments require access to the corresponding API. GPT and subscription judge commands require the Codex CLI signed into the corresponding subscription. Hosted releases and GPU inference can change generated text on rerun. Archive replay reproduces the original results.

## Optional SSH and Slurm setup

`--local-archive` takes a filesystem path. The optional SSH replay takes `--host` and `--archive`. Both use the archive layout in `config/replays.toml`.

The bundled WildSCOPE launcher uses SSH and Slurm. `config/cluster.example.toml` lists the settings for a reader's own cluster. The launcher reads them from `config/cluster.local.toml` or from the path in `COMPLETENESS_CLUSTER_CONFIG`. Git ignores the local settings file. `export-code --configure` fills in these values for exported scripts. Configured exports go under `build/` or outside the repository.

```sh
python3 run.py wildscope stage repro-brainstorming
python3 run.py wildscope submit repro-brainstorming
python3 run.py wildscope status repro-brainstorming
python3 run.py wildscope score repro-brainstorming
python3 run.py wildscope audit repro-brainstorming
```

`stage` prepares the 60-thread plan and both judges' test cases. `submit` starts 12 generation tasks. `score` runs after generation completes. It uses the signed-in Codex CLI, saves validated judgments beside the traces, and submits a GPU job that checks the quoted evidence. `audit` runs after that job finishes. Both scoring commands resume with cases that still need a judgment. `build/fresh/repro-brainstorming/` contains the aggregates. The [experiment plan](data/protocols/brainstorming-confirmation-20261130.md) records the comparison and scoring rules.

## Offline annotation

The [annotation folder](annotation/) contains the browser tool, an offline preview, and instructions for preparing reviewer packs.
