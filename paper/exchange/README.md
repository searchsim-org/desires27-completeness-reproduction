# Does reading peers' replies help?

[Does choosing complementary members help?](../selection/) compares both groups before and after exchange.

[What members learn from peers](#which-positions-do-members-pick-up-from-peers)

[Repeating each exchange](repeats) separates the gain from trying again from the gain of changing how members communicate. [Which perspectives overlap?](../figures#do-the-societies-cover-the-same-positions)

[Table 1](../results#what-does-exchange-add) compares four ways to continue the same interviews. [Figure 2](../figures) follows the first matches in ten discussions. The table averages all 300.

In [one complete exchange](https://huggingface.co/datasets/searchsim/agent-society-completeness/blob/main/EXAMPLE.md), members discuss inflation. The [exchange records](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/exchanges/study) show what each member could read. For 30 questions, the [initial interviews](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/shared_start/study) and [scores by turn](https://huggingface.co/datasets/searchsim/agent-society-completeness/viewer/task_baselines/study) allow comparisons from the same starting answers.

Eight members start from the same interviews, speak in the same order and share the first reply. Both societies can revisit their own contributions. Only one can read the four most recent replies from other members. This comparison isolates access to later replies under the stated stopping rule. Two single agents receive the same interviews.

The sample contains 25 discussions per reference-size quartile in each of three communities. We exclude questions flagged for prior use or reserved for calibration. These discussions also occur in the broader study.

At 84,000 tokens, discussion trails private revision by 0.5 percentage points under Gemma and 1.1 under Qwen. The [paired differences and 95% confidence intervals](../results#paired-differences) also cover the comparison at 16 replies.

## Other ways to exchange information

| Comparison | What varies |
| --- | --- |
| Ordinary discussion and private revision | Access to the other members' interviews |
| Facilitated and ordinary discussion | A facilitator asks for clarification and members see recent replies |
| Recent replies and private revision | Recent replies replace the private reply history |
| Gap-directed moderation and fixed order | Which aspect receives attention next |
| Selective consultation and rotation | Who speaks next, given the same running memory |
| Peer critique and selective consultation | Another member comments before the speaker revises |

The selective rule uses words in the interviews and recent context to choose a speaker. It can return to the same member. The gap rule uses a fixed list of aspects. Neither consults reference perspectives. The [exact rules](../../dataset/code/messages.py) show the text available on each turn. The methods above cover different subsets. [Sample sizes](../../dataset/estimates/comparisons.csv) accompany each comparison.

[Controlled prompt](../../prompts/generation/controlled.txt) · [Exchange prompt](../../prompts/generation/exchange.txt) · [Speaker instructions](../../prompts/generation/instructions.json) · [Gemma estimates](../../dataset/estimates/study-gemma-summary.json) · [Qwen estimates](../../dataset/estimates/study-qwen-summary.json) · [Speaker counts](../../dataset/estimates/exploratory-speakers.csv)

`python3 code/analysis/controlled.py` checks all controlled comparisons. `python3 code/analysis/trace.py --method access` follows one exchange. The same command with `--method no-access` follows its paired continuation.

[Reproduce the paper](..) · [Results](../results) · [Prompts](../../prompts)

<a name="which-positions-do-members-pick-up-from-peers"></a>

## Which perspectives do members pick up from peers?

In the [comparison with source excerpts](../reference/#does-seeing-the-opinions-help), eight members answer twice. We repeat the second round with the same members, excerpts and first replies. In one case members can read all eight replies. In the other they can read only their own.

For 2,750 perspectives, at least one member received a supporting excerpt in the first round and at least one received none for that perspective in either round. We ask whether any member in the latter group expresses the perspective in full. We retrieve the two closest eligible replies per perspective and condition by character similarity and give the pooled replies to each judge.

| Gain from sharing, in percentage points | Gemma | Qwen |
| --- | ---: | ---: |
| Already expressed in the first round | 4.0 | 3.7 |
| Missing in the first round | 1.2 | 0.9 |
| Either | 5.3 | 4.6 |

Both rows use all 2,750 perspectives as the denominator. We round after adding the two gains. They describe what members without an excerpt recover. A perspective already expressed by anyone adds nothing to society recall.

Across all 7,625 reference perspectives, we also check the two closest replies per round from any member. The change in mean society recall is −0.4 percentage points under Gemma (95% CI [−0.9, 0.2]) and −0.6 under Qwen (95% CI [−1.2, 0.1]). This comparison fixes the number of replies. Reading peers’ replies costs additional input tokens.

[Estimates and paired intervals](../../dataset/estimates/sharing.csv) give the weighted differences for all eligible perspectives (`gain_peer_recall`), those already expressed (`gain_peer_repeat_recall`), those missing (`gain_peer_new_recall`) and the whole society (`gain_added`). The first three weight eligible perspectives by discussion sampling weight. The last averages discussion scores.
