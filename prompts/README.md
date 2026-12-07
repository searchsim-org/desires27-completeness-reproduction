# What the agents and judges saw

Each agent receives the [system message](generation/system.txt). The [prompt builder](../dataset/code/messages.py) inserts the question, role and visible replies. The [exchange records](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/exchanges/study) identify the replies available on each turn.

| Task | Exact wording |
| --- | --- |
| Give an independent answer (Figure 1) | [Roles and profiles](generation/roles.json), [interview](generation/interview.txt) |
| Ask one agent to consider all roles | [Single agent](generation/individual.txt) |
| Continue the same interviews (Table 1 and Figure 2) | [Controlled exchange](generation/controlled.txt), [speaker instructions](generation/instructions.json) |
| Choose whom to consult | [Exchange template](generation/exchange.txt), [speaker instructions](generation/instructions.json) |
| Score a reply against the human reference | [Full, partial, absent or unclear](judging/match.txt) |
| Check whether a reply expresses the whole perspective | [Independent review](judging/independent.txt) |
| Choose complementary members | [Roles](selection/perspectives.txt), [answers](selection/inventory.txt), [selection](selection/choose.txt), [individual ranking](selection/rank.txt), [matching](selection/focused.txt) |
| Find perspectives outside the reference | [Extract](additional/extract.txt), [group](additional/group.txt), [screen](additional/screen.txt), [locate evidence](additional/evidence.txt) |

The public tables display Harper’s role as Employee. The prompt files retain the wording used during generation.

[Example judgment](../paper/judging/example.md) · [Generation and scoring code](../code/generate)
