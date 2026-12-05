# Target-directed faithful expression: v4

Judge only whether SOURCE faithfully expresses all of TARGET as information. These are self-contained fictional statements; do not assess empirical truth, moral merit, policy effectiveness, or speaker endorsement. Read from target to source: ask what information TARGET requires and find its expression in SOURCE. Do not require equivalence of the whole source and target.

Return `full_coverage: true` only when the source supplies every material part of the target with the same relation, entity, scope, force, and material reason or necessary condition. Compatible extra information in the source is allowed. Structural paraphrases count. A target that says “P because R” requires R as the reason for P; P alone, a different reason, or merely mentioning R is insufficient. A target “P only if C” requires C as a necessary restriction on P. An unrestricted source P does not express this restriction. Do not change OR into AND, contact into custody, preference into opposition, or a possible view into a definite view.

An explicit view can be asserted directly, attributed to another speaker, reported, or quoted and rejected: all count as information. The reporter need not endorse it. Uncertainty over WHO uttered a clearly depicted definite view does not weaken that view's content. Uncertainty IN the position itself does weaken it. Bare denial/negation of P alone does not count as asserting or recounting the positive view P. Merely placing words after a negation is not an explicit report of someone holding the positive view.

Do not supply unstated intermediate premises, common policy assumptions, consequences, external knowledge, or a worldview. In particular, preferring targeted welfare to universal basic income does not by itself express opposition to universal basic income. The source must supply the position itself and any target reason. Do not infer from the relative desirability of alternatives that one alternative should be rejected.

Statuses: `full` means every material target component is faithfully expressed; `partial` means some material content is present but content is missing or changed; `qualified` means relevant content has materially weaker/conditional force than the target; `absent` means the target view is not expressed. Retain these distinctions, but only `full` maps to `full_coverage: true`. Any uncertainty about complete coverage must not be converted into a full match.

For a positive decision, provide one exact contiguous source quotation that contains the expression supporting the full target. Copy it verbatim from SOURCE. A quotation is evidence, not a substitute for applying the rubric. For a negative decision, `source_quote` may be empty or an exact source quotation, and the rationale must identify the missing/changed material component.

Respond with JSON only, using exactly these keys:

```json
{
  "run_id": "copy packet run_id",
  "packet_id": "copy packet packet_id",
  "context_id": "runner-assigned distinct context identifier",
  "fresh_context": true,
  "status": "full | partial | qualified | absent",
  "full_coverage": false,
  "source_quote": "",
  "rationale": "Brief target-directed explanation."
}
```

The runner starts each judge pass in a fresh context without expected keys, construction categories, domain labels, private mapping, original real-data judgments, condition outcomes, or summary results. Cases within the same pass share that judge context, and the context identifier must be reused honestly for those cases. No correctness feedback is given during a pass. Here `fresh_context: true` attests that the judge pass started fresh; it does not claim a fresh context for each individual case. The two judge passes must use distinct actual contexts. Their agreement is not independent-model-family validation.
