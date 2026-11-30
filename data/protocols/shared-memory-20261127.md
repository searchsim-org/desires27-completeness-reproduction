# Sharing earlier discoveries

Does a shared record help agents recover more perspectives after the same starting answers? The study uses five development questions and two paired repetitions with Qwen2.5-7B-Instruct and Mistral-7B-Instruct-v0.3. It compares the matched-start society and the solo agent with a third procedure. In that society, members have private memories and can read the starting answers, with no record of later updates.

All three procedures share ten starting answers, the first follow-up answer, and the same later prompts and role order. Where a shared record is available, it keeps a 64-token excerpt of the latest answer for each of six aspects. Each private memory holds up to 144 tokens. Update the records by a fixed rule and count all tokens used to read them. Allow up to 24,000 continuation tokens and 20 turns. Charge the common starting answers equally.

The main comparison isolates access to later updates by comparing the two societies. A second compares the society with a shared record to the solo agent with the same record, to test the effect of separate private memories. Count new full positions across all follow-up answers at the common budget and at 17 turns. Report full-or-partial recall separately. Where the saved judgments permit it, count how often later turns repeat a position.

Average repeats within questions and give the five questions equal weight. Reuse judgments for identical text. A second judge reviews matches exclusive to each procedure and a sample of misses. Keep disagreements about full credit unresolved. The planning target is two percentage points. Keep the raw traces on the cluster and reserve the remaining questions for confirmation.
