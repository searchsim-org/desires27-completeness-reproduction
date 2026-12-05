# Figures

## How much does each member add?

![Full recall by group size](membership.png)

[Figure 1 estimates](../results/comparisons.csv) cover 300 discussions. Circles and squares distinguish the models answering the question. Color identifies the judge. The shaded range shows how recall changes if every unresolved match counts. The adjacent table compares independent answers with one agent at comparable token use.

## When does each position first appear?

![Positions across four methods](exchange.png)

Each human position stays in the same place across panels. A circle marks the first full match. A diamond marks the first partial match if no later reply expresses the whole position. Orange triangles mark additional positions that both judges group alike and trace to the same reply. Turn zero covers the interviews.

[Qwen judgments](map.csv) · [Gemma judgments](map-gemma.csv) · [Full comparison](../exchange/)

The map shows 337 human positions and 53 candidate additions across ten discussions. For each community with complete public evidence, we take the first five eligible discussion IDs. The map illustrates individual matches. Table 1 covers all 300 discussions.

In the CSVs, `r` identifies a human position and `a` an addition. The ID belongs to the question. For additions it identifies Gemma's representative. The symbols `o`, `D` and `^` denote full, partial and additional positions. A blank symbol leaves the position unmarked.

## Reproduce

`python plot.py` writes both figures, the alternative map under Gemma and the single-agent table to `build/`. It needs NumPy, Matplotlib and LaTeX with dvipng. The plotted values and coordinates are included.

[positions.py](positions.py) reconstructs the maps from the [public tables](https://huggingface.co/datasets/searchsim/agent-society-completeness/tree/507652105c99191246ca4d53713a6298e95d0b4c/data). It checks each discussion against the published counts. This step also needs DuckDB and scikit-learn.

```sh
python positions.py path/to/data
python plot.py build
```

The required Parquet tables are `shared_start`, `task_references`, `discovery`, `coverage`, `exchanges`, `read_additions`, `additional_counts` and `additional_evidence`. The projection uses character sequences of three to five letters. Identical texts share coordinates. Distance plays no part in judging matches.

## Do the societies cover the same positions?

Across all 300 discussions, the judges credit the following positions **after** the interviews. Each entry counts a distinct position within a discussion. Only full matches count.

| Positions | Private revision only | Both | Sharing only |
| --- | ---: | ---: | ---: |
| Human reference, Gemma | 113 | 115 | 82 |
| Human reference, Qwen | 258 | 169 | 166 |
| Additional, identical groups | 637 | 120 | 518 |

Of the 82 positions Gemma credits only to sharing, Qwen puts 11 in the same category. The [cross-tabulation](judge-overlap.csv) shows where the others went. [Totals](overlap.csv) include the interviews and positions neither society covered. Table 1 averages discussion scores with sampling weights, so its percentages differ from pooled counts.

`python overlap.py path/to/data` checks both tables against the discussion counts. It uses DuckDB and the same public release, including `groups` and `eligible_replies`.
