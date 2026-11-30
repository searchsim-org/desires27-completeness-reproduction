# Solo brainstorming with a short record

The study compares ten independent answers with one agent that keeps a short record of its earlier ideas. Both models, Qwen2.5-7B-Instruct and Mistral-7B-Instruct-v0.3, use the five development questions, two repetitions per question, and the same briefs across procedures. Reuse the archived independent answers. Generation has no access to the references.

The solo agent receives five briefs in its first call and the remaining five in its second. The first answer has a 1,150-token cap. In the second call, include short position labels extracted from the first answer by a fixed rule. If at least 192 output tokens remain after supplying all briefs and the record, make a third call to explore missing perspectives. The record requires no model calls. Use the same ceiling of 3,600 input and output tokens for both procedures and report what each uses.

Count distinct reference positions fully expressed anywhere in the answers. Require the supporting passage to come from one answer. Report full-or-partial recall and the positions found by only one procedure separately. Average the two repeats within each question, then give the five questions equal weight. Reuse the original judgments for archived answers and apply the same matching rule to new answers.

A second judge reviews up to 60 pairs per model. Sample up to 20 full matches credited only to each procedure and up to 20 positions graded below full in both. Leave disagreements unresolved. Report the resulting ranges and the difference for each question. The target for planning is two percentage points. Keep the reserved questions out of development.
