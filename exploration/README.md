# Explore an example

For an exchange from the larger study, see [the inflation discussion](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md). It includes the interviews, replies, reference positions and both judges’ decisions.

Open [index.html](index.html) in a browser. The page works offline. The library-hours example uses authored replies and illustrative labels.

The coverage table shows full, partial, absent, and unclear matches at the 11,000 follow-up token allowance. Click a reference position to see which replies received credit and the passage each judgment cites.

[examples.json](examples.json) contains the text, positions, individual judgments, and token counts. The [development results](../earlier/results/communication/sharing-replies.json) report the empirical comparison.

```sh
python3 exploration/render.py exploration/examples.json exploration/index.html
```
