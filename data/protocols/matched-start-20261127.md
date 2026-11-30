# Keep the starting answers fixed

Does keeping a separate memory for each role help the society find more perspectives? The study uses five development questions and two paired repetitions with Qwen2.5-7B-Instruct. Both procedures see the same ten archived answers in full on the first follow-up and in 48-token excerpts afterward.

Both procedures rotate through the same ten roles and six exploration prompts. Both can see a shared record with the latest 64-token excerpt for each of the six aspects. In the society, each role keeps its own private memory. One solo agent carries its private memory across roles. Each call reads up to 144 tokens of private memory. Build the records by a fixed rule and charge the tokens required to read them.

Generate the identical first follow-up once and count it toward cost and discovery for both procedures. Use paired generation seeds. Allow up to 20 turns and 24,000 input and output tokens after the common start. Start a turn only if its prompt and 160-token output allowance fit. Report the cost of the initial answers separately.

Count new full positions over all follow-up answers, using the entire question reference as the denominator. Also report recovery among positions known to be missing initially, full-or-partial recall, and the comparison at the same number of turns. Reuse one judgment for each common starting position. If a starting judgment is unresolved, apply that uncertainty to both procedures. A full match requires evidence within one answer.

Average the two repeats within each question and give the five questions equal weight. Report question-level ranges and their average. Use two percentage points for planning. The development evidence supports a direction only if the bounds exclude zero. Confirmation requires a second judge on natural cases and questions outside development.
