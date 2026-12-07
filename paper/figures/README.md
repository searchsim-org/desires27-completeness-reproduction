# Figures

## How much does each member add?

[Figure 1](../results/#how-much-does-pooling-add) shows mean recall across 300 discussions. The lines count confirmed matches. Shading shows how far recall could rise if every unclear match counted. [Compare with one agent](../results/#could-one-agent-cover-as-much).

<a name="when-does-each-position-first-appear"></a>

## When does each perspective first appear?

Each human perspective stays in the same place across panels. A circle marks the first full match. A diamond marks the first partial match if no later reply expresses the whole perspective. Orange triangles mark additional perspectives that both judges group alike and trace to the same reply. Turn zero covers the interviews.

[Figure 2 counts](../selection/) · [Both judges and all four panels](../../dataset/selection/map.csv)

The maps show 337 reference perspectives from ten discussions. Each group starts from its own interviews. The [full comparison](../selection/) covers 300 discussions.

## Reproduce

Run these commands from the repository root with NumPy, Matplotlib and LaTeX installed.

```sh
python3 code/plots/plot.py
python3 code/plots/selected_exchange.py
```

The first command draws Figure 1 and the comparison with single agents. The second draws Figure 2 for each judge and writes the counts to `build/selection/`. The paper uses Qwen.

## Comparison with single agents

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
