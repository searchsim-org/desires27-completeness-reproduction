# Generation and judging

[Saved comparisons](../../paper) run without a model. The commands below generate fresh replies and can incur charges. The library question is fictional. The [third-party elections example](../../paper/judging/example.md) comes from the study.

The [evaluation guide](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/evaluation/README.md) explains how to score new replies. The [inflation example](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md) includes the saved judgments, so you can reproduce recall at each turn without model calls.

## Inputs

- [Roles](../../prompts/generation/roles.json) list the name, role and standpoint brief of each candidate.
- [Generation prompts](../../prompts/generation) include the system message, private interviews, single-agent instructions, exchange and controlled access to peer replies.
- [Matching](../../prompts/judging) includes both the main and independent instructions.
- [Additional positions](../../prompts/additional) covers extraction, grouping, screening and evidence.

The [prompt reconstruction](../../dataset/code/messages.py) uses the recorded choices and replies. The [generator](generate.py) makes fresh choices from the interviews. Repeated sampling, provider changes and batch order can change replies and judgments.

## Fresh runs

The adapter accepts a chat completions endpoint in `MODEL_URL`, including its API version path. `MODEL_KEY` supplies an optional bearer token. `MODEL_NAMES` accepts a JSON mapping from study names to served names. The endpoint must report token usage and support the requested models. Keep credentials outside the repository.

```sh
python3 code/generate/test_design.py
python3 code/generate/generate.py code/generate/question.json build/example --design controlled
python3 code/generate/prepare.py build/example code/generate/question.json code/generate/example.json > build/packet.json
python3 code/generate/score.py build/packet.json build/decisions
```

Only the first command uses a simulated endpoint. The generator receives the question, its ID and community. References enter at the preparation step. Each run needs a fresh output directory.

| Design | What runs |
| --- | --- |
| balanced | Independent answers, both individual comparisons, profiles, selection and exchanges |
| shared | Rotation, consultation, critique and both single agents with Gemma and Qwen |
| shared with `--deepseek` | Gemma and DeepSeek, without critique |
| controlled | Access, private continuation and both single agents. `--reverse` changes which family speaks first. |

Generation uses temperature 0.6. The normal reply cap is 512 tokens. A single long answer allows 4,608, a facilitator 96 and a critic 160. The question ID seeds assignment. Selection rotates families, breaking ties in seeded random order. The shared comparison chooses eight interviews by marginal vocabulary. The controlled comparison draws eight at random. All 32 interviews count toward cost.

## Reading the outputs

Each generation directory contains a receipt and one file per call. The receipt lists initial answers, public replies and charged calls. The preparation command selects the common-start comparison eligible for the additional-position audit. It excludes critique and private instructions. Other balanced comparisons remain in the receipt. The two membership lists identify which anonymous replies fit each allowance.

The scorer compares the interviews and eligible replies with every reference position. Each judge writes a score file. The evidence directory retains individual responses and normalized spans. For a hand-built input, [example.json](example.json) gives the required fields. Omit initial answers to run only reference matching.

For the pooled audit the judges see the initial answers separately. They group proposals, compare each group with the references and interviews, and locate evidence in later replies. The grouping procedure considers candidates in batches of up to 32. Equivalent proposals split across batches may survive separately. The output retains both judges' decisions. A malformed response that remains unresolved can stop this fresh audit. Historical runs also used explicit format reminders on retries.

Fresh calls do not reproduce historical provider sampling or independent reviews. The [released decisions](../../dataset) support the numerical reproduction, including the actual membership and stopping choices for each question.

## Interviews and source excerpts

The [interview comparison](interviews.py) uses the same endpoint settings and scikit-learn. Each input contains an ID, a question and at least two reference positions with their original excerpts. The following example illustrates the format.

```json
{"id":"library","question":"Should the library open on Sundays?","reference":[{"position":"Open if more staff can be hired.","excerpts":["Only if the library hires more staff."]},{"position":"Extend Saturday hours instead.","excerpts":["I would keep it open later on Saturday."]}]}
```

`python3 code/generate/interviews.py question.json build/interviews` generates the independent interviews, ranks them and runs the separate source comparison. It saves calls and decisions for both judges. Reusing the output directory resumes the same question. Use a fresh directory when changing models.

The generators receive the question and their assigned instructions. Only the source comparison supplies excerpts. Reference summaries enter at judging. The [saved numerical records](../../dataset/checks/) reproduce the published comparisons without the original source text.
