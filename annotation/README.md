# Offline perspective review

[index.html](index.html) contains two made-up examples, one for each task. The page works offline in a browser.

The reference pilot asks whether a short statement represents a person's view and whether an answer expresses it. The generated-response pack asks only whether an answer expresses a supplied perspective. They use the same tool with different cards. Each pack has one page per reviewer so they can work independently.

| Study pack | Cards | Local reviewer pages |
| --- | ---: | --- |
| Reference pilot | 344 | [A1](packs/reference-pilot/annotator_A1.html) · [A2](packs/reference-pilot/annotator_A2.html) |
| Generated responses | 352 | [A1](packs/generated-responses/annotator_A1.html) · [A2](packs/generated-responses/annotator_A2.html) |

The study pages in `packs/` embed their cards. Git ignores that directory. The local copies use new pack identifiers. Backups from an earlier pack restore in its original page.

The pack builder takes a blinded JSONL file and an output directory.

```sh
python3 annotation/build_pack.py \
  --cards /path/to/blinded-cards.jsonl \
  --output /path/to/annotation-pack
```

The command writes an HTML page for each reviewer, a manifest, and a ZIP. Reviewers can save progress and export their labels from the browser. `audit_annotation_returns.py` checks the returned files and measures agreement.
