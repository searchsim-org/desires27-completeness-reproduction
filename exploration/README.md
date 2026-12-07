# Explore an example

For an exchange from the larger study, see [the inflation discussion](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md). It includes the interviews, replies, reference perspectives and both judges’ decisions.

Open [index.html](index.html) in a browser. The page works offline. The library-hours example uses authored replies and illustrative labels.

The coverage table shows full, partial, absent, and unclear matches at the 11,000 follow-up token allowance. Click a reference perspective to see which replies received credit and the passage each judgment cites.

[examples.json](examples.json) contains the text, perspectives, individual judgments, and token counts.

```sh
python3 exploration/render.py exploration/examples.json exploration/index.html
```
