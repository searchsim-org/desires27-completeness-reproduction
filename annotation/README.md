# Offline perspective review

[index.html](index.html) contains two made-up examples, one for each task. The page works offline in a browser.

The reference pilot asks whether a short statement represents a person's view and whether an answer expresses it. The generated-response pack asks only whether an answer expresses a supplied perspective. They use the same tool with different cards. Each pack has one page per reviewer so they can work independently.

The original packs contained 344 reference cards and 352 generated-response cards. The repository includes [example cards](example-cards.jsonl) and the tool. To try both tasks, build a sample pack from the repository root.

```sh
python3 annotation/build_pack.py --cards annotation/example-cards.jsonl --output build/example-pack
```

For a new study, replace the example file with blinded cards in the same format. Keep the original HTML pages for restoring backups.

The command writes an HTML page for each reviewer, a manifest, and a ZIP. Reviewers can save progress and export their labels from the browser. `audit_annotation_returns.py` checks the returned files and measures agreement.
