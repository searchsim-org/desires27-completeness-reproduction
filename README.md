# Completeness experiments

Code, results, and examples for *Measuring Completeness in Agent Societies*.

| Question | Materials |
| --- | --- |
| What do agents cover before exchange? | [Coverage](studies/coverage/) and the [study index](STUDIES.md#coverage-before-exchange) |
| What do agents add by reading one another's replies? | [Communication](studies/communication/) and [results](results/communication/) |
| Which positions count as recovered? | [Measurement](studies/measurement/) and the [matching prompt](prompts/measurement/match.txt) |
| What did the agents say? | [Offline examples](exploration/index.html) and [inspection guide](exploration/README.md) |

## Reproduce the results

Python 3.11 or newer runs the checks and tables. Matplotlib renders the figure.

```sh
python3 run.py verify
python3 run.py materials --tables-only
python3 -m pip install -r requirements-figure.txt
python3 run.py materials
```

`build/` contains the tables in LaTeX and CSV and the coverage figure in PDF, PNG, and CSV. CSV values are unrounded.

```sh
python3 -m studies.communication.summarize exploration/examples.json
```

The example summary lists new full matches, positions first found in later replies, and partial positions that become full. [STUDIES.md](STUDIES.md) describes the experiment inputs, generation, and scoring.
