# Give solo brainstorming the rest of the budget

The comparison keeps all ten independent answers. The solo agent receives all ten briefs and the same total token budget used by the independent answers. The solo agent starts from its three original calls and can make up to six more calls to explore missing perspectives. Each uses the same prompt and a 144-token record built by a fixed rule.

Count each new prompt and answer. Start another call only if at least 96 output tokens fit. Record the unused budget. If the original three calls already exceed the budget, retain them at their actual cost and make no further calls for that pair. Report how often that happens and the largest cost difference.

Reuse judgments for the previous answers and score the new ones with the same rubric. Report full recall and full-or-partial recall on the development questions. Keep the reserved questions for confirmation.
