# Figures

## How much does each member add?

[Figure 1 estimates](../../dataset/estimates/comparisons.csv) cover 300 discussions. Circles and squares distinguish the models answering the question. Color identifies the judge. The shaded range shows how recall changes if every unresolved match counts. The adjacent table compares independent answers with one agent at comparable token use.

<a name="when-does-each-position-first-appear"></a>

## When does each perspective first appear?

Each human perspective stays in the same place across panels. A circle marks the first full match. A diamond marks the first partial match if no later reply expresses the whole perspective. Orange triangles mark additional perspectives that both judges group alike and trace to the same reply. Turn zero covers the interviews.

[Qwen judgments](../../dataset/maps/map.csv) · [Gemma judgments](../../dataset/maps/map-gemma.csv) · [Full comparison](../exchange)

The map shows 337 human perspectives and 53 candidate additions across ten discussions. For each community with complete public evidence, we take the first five eligible discussion IDs. The map illustrates individual matches. Table 1 covers all 300 discussions.

In the CSVs, `r` identifies a human perspective and `a` an addition. The ID belongs to the question. For additions it identifies Gemma's representative. The symbols `o`, `D` and `^` denote full, partial and additional perspectives. A blank symbol leaves the perspective unmarked.

## Reproduce

The [plotting code](../../code/plots/plot.py) reads the saved estimates and coordinates. NumPy and Matplotlib suffice. The output goes to the ignored build directory.

```sh
python3 code/plots/plot.py
```

The [map reconstruction](../../code/plots/positions.py) takes the directory of [public Parquet tables](https://huggingface.co/datasets/searchsim/agent-society-completeness/tree/main/data) as its argument. It also uses DuckDB and scikit-learn.

The required Parquet tables are `shared_start`, `task_references`, `discovery`, `coverage`, `exchanges`, `read_additions`, `additional_counts` and `additional_evidence`. The projection uses character sequences of three to five letters. Identical texts share coordinates. Distance plays no part in judging matches.

<a name="do-the-societies-cover-the-same-positions"></a>

## Do the societies cover the same perspectives?

Across all 300 discussions, the judges credit the following perspectives **after** the interviews. Each entry counts a distinct perspective within a discussion. Only full matches count.

| Perspectives | Private revision only | Both | Sharing only |
| --- | ---: | ---: | ---: |
| Human reference, Gemma | 113 | 115 | 82 |
| Human reference, Qwen | 258 | 169 | 166 |
| Additional, identical groups | 637 | 120 | 518 |

Of the 82 perspectives Gemma credits only to sharing, Qwen puts 11 in the same category. The [cross-tabulation](../../dataset/maps/judge-overlap.csv) shows where the others went. [Totals](../../dataset/maps/overlap.csv) include the interviews and perspectives neither society covered. Table 1 averages discussion scores with sampling weights, so its percentages differ from pooled counts.

`python3 code/plots/overlap.py path/to/data` checks both tables against the discussion counts. Both reconstruction scripts write to `build/maps/`. It uses DuckDB and the same public release, including `groups` and `eligible_replies`.
