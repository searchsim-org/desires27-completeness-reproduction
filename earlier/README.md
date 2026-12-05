# Earlier experiments

For the figures and table in the paper, use the [reproduction guide](../paper/). Run the commands here from the repository root.

| Question | Materials |
| --- | --- |
| What do agents cover before exchange? | [Coverage](studies/coverage/) and the [study index](#coverage-before-exchange) |
| What do agents add by reading one another's replies? | [Communication](studies/communication/) and [results](results/communication/) |
| Which positions count as recovered? | [Measurement](studies/measurement/) and the [matching prompt](prompts/measurement/match.txt) |
| What did the agents say? | [Offline examples](../exploration/index.html) and [inspection guide](../exploration/README.md) |

## Reproduce the earlier results

Python 3.11 or newer runs the checks and tables. Matplotlib renders the figure.

```sh
python3 run.py verify
python3 run.py materials --tables-only
python3 -m pip install -r earlier/requirements-figure.txt
python3 run.py materials
```

`build/` contains the tables in LaTeX and CSV and the coverage figure in PDF, PNG, and CSV. CSV values are unrounded.

```sh
python3 -m studies.communication.summarize exploration/examples.json
```

The example summary lists new full matches, positions first found in later replies, and partial positions that become full. The sections below describe the inputs, generation and scoring.

## Coverage before exchange

`studies/coverage/` computes recall as independent answers are added. The [population and membership code](pipeline/full-rq-execution-20261105-v1/standard-generation/) varies group size, profiles, and token allowances. The [interview study](pipeline/interview-design-20261118/) and [member selection](pipeline/membership-direct-20261122/) compare complementary answers, individual ranking, and balanced random draws.

The [single-agent comparisons](pipeline/brainstorming-confirmation-20261130/) use common role briefs and compare pooled independent answers with one answer or several turns from one agent. Their analysis accounts for answer length and total tokens.

## Communication

[Communication code](studies/communication/) runs shared replies, private replies, and a single-agent baseline for each model family. The society conditions share the starting answers, members, and speaker order. The peer-completion comparison gives the original author and a different member from the same model family the same starting passage and open question. The human reference enters only during scoring.

```sh
python3 -m studies.communication.run exploration/examples.json build/example-1 \
  --example 1 --models config/models.local.json
```

The model file follows [config/models.example.json](../config/models.example.json). Each model entry names environment variables for an OpenAI-compatible API URL and key. The URL includes the API prefix expected by the provider. The optional `options` fields depend on the endpoint. The runner accepts a single example object or the full example file. It saves answers and token use in `trace.json`. `--design consultation` runs the fixed-rotation and selective-consultation comparison. Generated answers can differ across runs.

[Communication results](results/communication/) contains the 12-discussion estimates for each pairing, the adjudicated selective-consultation comparison, and the speaker-use checks. The [discussion](pipeline/interview-interaction-20261119/), [shared memory](pipeline/shared-memory-20261127/), and [gap-directed moderation](pipeline/gap-directed-20261129/) studies are also available.

## Measurement

[Dataset sources](data/sources.toml) lists the data and reference construction. [Judgment code](studies/measurement/judgments.py) prepares one packet per answer and checks that every positive judgment cites exact text from that answer. Use the [matching prompt](prompts/measurement/match.txt) with the packets.

```sh
python3 -m studies.measurement.judgments packets build/example-1/trace.json references.json build/packets.json
python3 -m studies.measurement.judgments attach build/example-1/trace.json references.json build/scored.json --decisions votes.json
python3 -m studies.communication.summarize build/scored.json --allowance 11000
```

`references.json` maps reference IDs to positions. `votes.json` maps answer IDs to lists of judgments with `id`, `label`, and `quote`. The available labels are full, partial, absent, and unclear. [Exploration](../exploration/) shows the stored answers and judgments.

## Replay saved runs

```sh
python3 run.py list
python3 run.py replay topic-matrix --local-archive /path/to/archive
python3 run.py export-code topic-coverage-20261123-v1 build/topic-coverage-code
```

[Replay inputs](../config/replays.toml) specifies the archive layout. Replay compares the result with the packaged aggregate. The exported code includes its prompts.
