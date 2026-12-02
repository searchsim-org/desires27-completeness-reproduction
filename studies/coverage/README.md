# Coverage before exchange

`accumulation` counts distinct reference positions as answers are added at sizes 1, 2, 4, 8, and 16. It takes the scored answers, the human reference, and the answer order. Full recall and recall with partial matches are reported separately.

[Study index](../../STUDIES.md#coverage-before-exchange) links to the group-size, membership, and single-agent experiments.

```sh
python3 -m studies.coverage.summarize exploration/examples.json
```
