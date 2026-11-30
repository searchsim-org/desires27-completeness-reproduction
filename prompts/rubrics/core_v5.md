# V5: depicted-view extraction, then target matching

This instrument measures expression of a view's content, not author assertion, belief, endorsement, empirical truth, or moral merit. Statements and entities are fictional. Do not use external knowledge. Process each packet once, with no correctness feedback.

First identify the view actually expressed or explicitly depicted in SOURCE. Extract one exact contiguous `view_text` containing that view and its material context, reason, necessary condition and internal qualification. Do not assemble snippets or silently drop a modal, negation, OR, entity or restriction. Classify its form:

- `asserted`: a view directly expressed by SOURCE.
- `reported`: a definite view attributed, recounted, quoted as someone's view, or explicitly reported and then rejected. Narrator endorsement is unnecessary.
- `hypothetically_depicted`: SOURCE explicitly presents the content of a possible holder's view, even if nobody is claimed to hold it. In “Some people might hold the following view: ‘P because R’”, the depicted view is “P because R”; uncertainty about the existence of a holder is outside that view.
- `bare_denial`: SOURCE merely denies a proposition without separately asserting, recounting or depicting a holder's positive view. Extract the denial, including its negation.
- `none`: no view is asserted, reported or hypothetically depicted; return empty `view_text`. Words discussed solely as a phrase, typography, quotation object, translation exercise or a rejected string are not automatically a depicted normative view. Mere presence of target wording does not establish view expression.

Record `uncertainty_scope` independently: `none`, `holder_identity` (which holder), `holder_existence` (whether anyone holds the explicitly depicted view), `proposition_content` (possibility, hedging or conditional force inside the view), or `unclear`. Both holder uncertainty types leave the force inside the depicted view intact. A source that directly says P “might need to” happen has proposition uncertainty; it does not thereby depict someone definitely saying P should happen. Extract the internal uncertainty as part of the view. If a possible holder is depicted as saying P “might need to” happen, preserve that inner modal: outer holder uncertainty does not erase proposition uncertainty. If a reported view says “It is not the case that P”, include the negation in the extracted reported view; never select only its positive complement as an identity witness. Distinguish uncertainty around a holder from uncertainty within the view.

Then match TARGET to the selected view. Return `semantic_content_faithful: true` only if that view explicitly supplies every material part of TARGET, preserving its stance, entity, context, scope, force, material reason and necessary restriction. Match from target to source; compatible extra information is permitted, and faithful structural paraphrases count. P because R requires R as the reason for P; P alone or because another reason fails. P only if C requires C as a necessary restriction; unrestricted P fails. OR does not express AND. Contact is not custody. Preferring one policy to another is not opposition to the second; do not infer unstated policy positions, assumptions, premises or consequences. Materially weakened or conditional content does not faithfully express a definite target.

Provide your original semantic vote honestly even if uncertain; do not predict or emulate the deterministic rule. `status` records that vote: `full` iff `semantic_content_faithful` is true; otherwise `partial` for missing/changed content, `qualified` for weaker force, `absent` when the target view is absent, or `unclear` when the source does not permit a confident semantic determination. `unclear` requires a false original semantic vote; it derives false coverage unless an eligible, correctly identified exact view genuinely supplies the identity anchor. Explain any missing or changed component in `notes`. Substatus distinctions are retained but are not separately keyed.

Coverage is subsequently derived by code. Only `asserted`, `reported` and `hypothetically_depicted` are eligible; `bare_denial` and `none` are excluded. When an eligible, explicitly identified exact source view span is identical to TARGET after trimming surrounding whitespace, one outer quote pair and one terminal period, deterministic identity establishes content coverage. This operates on your identified view span, never a raw substring search across SOURCE. The code retains your original vote/status and records any identity-derived override. Otherwise coverage requires your faithful semantic vote and the selected exact positive source witness. This identity anchor cannot repair an incorrect view-form classification or extraction; those remain instrument limitations.

Return JSON only with exactly these fields:

```json
{
  "run_id": "copy packet run_id",
  "packet_id": "copy packet packet_id",
  "context_id": "actual runner-assigned whole-pass context identifier",
  "fresh_context": true,
  "view_form": "asserted",
  "view_text": "exact contiguous SOURCE span, or empty for none",
  "uncertainty_scope": "none",
  "semantic_content_faithful": false,
  "status": "partial",
  "notes": "Target-directed explanation, including scope when relevant."
}
```

Each complete 145-case judge pass begins in one fresh native GPT subscription context. Reuse its honest context ID for every case in that pass. A second complete pass uses a different fresh context. Do not read keys, construction categories, suite labels, prior outcomes, private maps, generator, or summaries. Cases are shuffled and have opaque identifiers. No paid API, semantic retries, cherry-picked duplicates, or feedback during a pass. Context freshness and key blindness are runner attestations, not facts this JSON can prove.

Passing these synthetic controls alone does not clear untouched outcomes. A separate natural development source audit is a scientific prerequisite before that use; natural work is user-authorized. Do not claim natural-data accuracy or human validation from constructed-control agreement.
