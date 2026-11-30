# Completeness experiments

This repository contains the experimental materials for *Measuring Completeness in Agent Societies*.

## Rebuild the paper materials

The tables and figure data require Python 3.11 or newer. Matplotlib renders the figure in PDF and PNG.

```sh
python3 run.py verify
python3 run.py materials --tables-only
python3 -m pip install -r requirements-figure.txt
python3 run.py materials
```

`build/` contains the 3 tables in LaTeX and CSV and the coverage-accumulation figure in PDF, PNG, and CSV. The CSV files contain values before rounding. `--output` changes the output directory. `--results` takes a directory with the same layout as `results/`.

| Material | Inputs |
| --- | --- |
| Brainstorming by model | Five-question topic matrix, hosted-provider summaries, and two-question 300-word comparisons |
| Discussion and split schedule | Archived position census and paired budget replay |
| Audit by question | Blinded initial-generation audit and matched-start continuation scores |
| Accumulation figure | Initial answers from the 32-candidate interview bank, with 200 nested samples per question |

## Replay an existing archive

Archive replay uses saved traces and judgments or stored aggregates. This repository contains aggregated results. The original study cards, traces, and individual judgments are stored separately.

```sh
python3 run.py list
python3 run.py replay topic-matrix --local-archive /path/to/archive
```

`config/replays.toml` lists the scripts and input paths relative to the archive. A replay either computes the result from saved traces and judgments or reads the stored aggregate. `build/replayed/` contains the results that match the packaged aggregates.

## Run an experiment

[STUDIES.md](STUDIES.md) lists each study's inputs, generation scripts, and scoring scripts. Studies that use an earlier run need its plans and inputs. The [study index](STUDIES.md#optional-ssh-and-slurm-setup) also documents an optional SSH and Slurm launcher.

## Review perspectives offline

The [offline annotation preview](annotation/index.html) contains one made-up example for each task. The [annotation instructions](annotation/README.md) describe both reviewer packs and the pack builder.

## Repository contents

[STUDIES.md](STUDIES.md) lists the runners, input banks, and analyses for each comparison. `results/` contains saved aggregates. `prompts/` contains the instructions and scoring rubrics. `data/sources.toml` lists dataset locations and the sources of reference positions. The original runner variants are in `pipeline/archive/`. The seven notes in `data/protocols/` record which questions, models, and comparisons each study used, how it counted tokens and matched perspectives, and how it handled disagreement between judges. [Source aliases](config/source-aliases.json) point identical files to a single packaged copy.

```sh
python3 run.py export-code topic-coverage-20261123-v1 build/topic-coverage-code
```

`export-code` restores the study filenames and includes the prompts. The exported scripts contain path placeholders.

The study archive contains the five-question OvertonBench development material and the recorded WildSCOPE splits. The 55 reserved OvertonBench questions have no completed position catalogue in this study.
