# Completeness experiments

Code and results for *Measuring Completeness in Agent Societies*.

The [dataset on Hugging Face](https://huggingface.co/datasets/searchsim/agent-society-completeness) links human positions to agent replies and individual judgments. [Read a complete exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) or [evaluate your own society](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md).

[Figure 1 and the development results in the short paper](paper/development/) cover twelve discussions. The folders below also include the larger comparisons.

| Question | Evidence |
| --- | --- |
| Completeness relative to what? | [Reference positions and cumulative recall](paper/reference/) |
| Why use several agents? | [Group size, roles and member selection](paper/membership/) |
| Is the gain simply due to generating more text? | [Tokens, words and turns](paper/cost/) |
| Does exchanging information itself help? | [Access to peer replies](paper/exchange/) |
| Are the findings specific to one model or dataset? | [Model families and collections](paper/transfer/) |
| Can we trust the measurements? | [Judge agreement and independent checks](paper/judging/) |
| What about relevant positions missing from the reference? | [Additional positions](paper/additional/) |

[Reproduce the comparisons](paper/) · [Dataset and field definitions](dataset/) · [Results](paper/results/) · [Prompts](prompts/paper/)

## Earlier experiments

| Question | Materials |
| --- | --- |
| What do agents cover before exchange? | [Coverage](studies/coverage/) and the [study index](STUDIES.md#coverage-before-exchange) |
| What do agents add by reading one another's replies? | [Communication](studies/communication/) and [results](results/communication/) |
| Which positions count as recovered? | [Measurement](studies/measurement/) and the [matching prompt](prompts/measurement/match.txt) |
| What did the agents say? | [Offline examples](exploration/index.html) and [inspection guide](exploration/README.md) |

### Reproduce the earlier results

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
