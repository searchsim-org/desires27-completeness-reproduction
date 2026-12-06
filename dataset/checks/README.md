# Interviews and individual judgments

[Recalculate](../../code/analysis/interviews.py) · [Read the selection comparison](../../paper/membership/#choosing-eight-members) · [Read the human check](../../paper/judging/#human-judgments)

Each line in `interviews.jsonl.gz` describes one of the 300 discussions. Question numbers are local to this file. The [Hugging Face collection](https://huggingface.co/datasets/searchsim/agent-society-completeness) contains the available text from the main experiments.

| Field | Meaning |
| --- | --- |
| community, quartile, weight | Community, reference-size stratum and sampling weight |
| support | Number of source excerpts for each position |
| shown | Whether we assigned that position’s excerpts to members in the withholding comparison |
| words | Length of each interview. The first eight use general roles. The next eight use roles derived from the question. Gemma and Qwen alternate, starting with Gemma. |
| choose, rank | Zero-based interview indices selected for complementary positions or ranked individually |
| private, sharing | Full match under each controlled method including interviews at 84,000 tokens |
| literal | Whether a judge credited the reference text against itself |
| grades | One row per reference position, one decision per interview |
| closed, half | Full match among the retrieved replies when members saw only the question or also saw excerpts for half the positions |

The last four fields appear separately under each judge. Only full matches earn credit. Gemma returned 89 invalid decisions among 122,000 interview comparisons. Qwen returned 858 invalid and 79 unclear decisions. The analysis resamples discussions within community and quartile 5,000 times and weights communities equally.

`agreement.json` contains anonymous counts. The original exports remain private. The first grade in each pair belongs to the first named judge.
