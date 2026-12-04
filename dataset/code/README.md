# Building the two editions

The [public tables](https://huggingface.co/datasets/searchsim/agent-society-completeness) contain the numerical records and selected text. The [field guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/GUIDE.md) describes their contents.

The [numerical analysis](../../paper/) runs from the released records. These exporters serve a different purpose. They require the original run archive, including private text, saved responses and study order.

| File | Input and output |
| --- | --- |
| export.py | Joins the experiment and generation archives by question, verifies answer text and usage, and writes one compressed record per study and question. |
| recover.py | Locates evidence in saved responses when a cached judgment differs from the analyzed grade. |
| messages.py | Reconstructs the role, visible calls and user prompt. A hash check covers every generation. |
| package.py | Keeps numerical fields and ordered method definitions. Checks the allowed character set and writes deterministic gzip batches. |
| tables.py | Produces the restricted text tables, checks group membership and resolves passage boundaries. |
| check_tables.py | Checks joins, scored answer coverage and file counts. Writes the text manifest with SHA-256 digests. |

```sh
python3 dataset/code/export.py EXPERIMENTS GENERATIONS WORK
python3 dataset/code/package.py WORK/records EXPERIMENTS/controlled/private/study.json NUMERICAL
for track in balanced gateway-supplement deepseek-balanced deepseek-remainder controlled overton
do
    python3 dataset/code/tables.py WORK/records TEXT "$track"
done
python3 dataset/code/check_tables.py TEXT
cp dataset/CARD.md TEXT/README.md
```

Use empty output directories. Python assertions must be enabled. Keep intermediate files and the text edition private. The character check catches free text but cannot guarantee anonymity. Review identifiers and permissions before distributing any derivative.
