# Selecting members and withholding excerpts

[General roles](roles.json) · [Roles derived from the question](perspectives.txt) · [Member instructions](inventory.txt)

The [selection prompt](choose.txt) asks what each answer adds. The [individual ranking](rank.txt) asks how much each answer covers on its own. The model sees the answers in shuffled order. A [format reminder](format.txt) requests a complete ranking when the initial replies omit or repeat identifiers.

The [judging prompt](focused.txt) asks for evidence and missing details before the decision. The [code](../../code/generate/interviews.py) supplies the question, the perspective and numbered passages. For interviews, we mix two answers from each role comparison per batch. For the withholding check, we pool the closest replies across conditions.
