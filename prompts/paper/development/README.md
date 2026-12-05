# Instructions for the twelve-discussion pilot

The twelve-discussion comparison uses the [same roles](../generation/roles.json) and [exchange template](../generation/exchange.txt) throughout. The [turn rules](../../../paper/development/generate.py) give the exact text and visible replies for each method. They differ from the larger study.

| Decision | Instructions |
| --- | --- |
| Is a summary supported by the original comments? | [Comments with or without extracted opinions](support.txt) |
| Do summaries repeat a position? | [Source and equivalence check](source_check.txt) |
| Which positions does a reply express? | [Main match](match.txt) |
| Which positions fall outside the reference? | [Discovery](discovery.txt) and [independent review](census.txt) |
| Do the reviewers agree on a passage? | [Passages](instructions.txt) and [review](review.txt) |
| Does the difference persist across replies? | [Initial history check](histories.txt) and [complete exchanges](../judging/independent.txt) |

The main scoring call supplies one reply as numbered passages and up to eight reference positions. Its instruction ends with the following output requirement.

> Return every requested ID. For full or partial give passage as an integer identifying one supplied passage containing the evidence, instead of copying quote and answer_id. For other labels omit passage.

The [saved grades](../../../paper/development/data/) include decisions recovered after format retries. The figure requires both judges to credit the same reply. The additional-position review considers every cited reply for the two compared methods.
