# Communication

`run.py` starts with eight answers and a speaker order. `--design sharing` compares shared and private replies with one agent per model family. If the input contains a completion target, it also compares a new reply from the original author and a peer from the same model family.

`--design consultation` compares fixed rotation, selective consultation, and one agent per family. The consultation rule uses words from the starting answers and recent replies. Saved pilot results and the speaker-use checks are in [results/communication](../../results/communication/).

`summarize.py` counts new full positions after the starting answers. It reports discoveries and partial-to-full matches separately. It applies the allowance to input and output tokens for later replies.

[Run commands](../../STUDIES.md#communication)

`--nominate` asks the first model to choose an unfinished position when the input has no target. The request includes the question and eight starting answers. The result records the nomination cost.
