# Using the local 27B teacher for FPL comparisons

[Run instructions](experiments.md#use-the-existing-teacher-for-comparisons) · [Machine-readable results](teacher.json) · [Pilot](results.md)

**Recommendation** · Use the existing 27B teacher with the two-order check for preference labels. Keep Python in control of factual validity. The [later GW16 check](#later-gw16-check) shows where rule training still performed better.

The [offline audit](offline-evaluation.md) separates overall support from the multiple-option cases that reach a model in the app. The two-order student has no demonstrated advantage on that subset.

## What changed

In the original pilot, all 24 teacher explanations passed the factual check. Every reply selected the sentence about the projected lead. A different player had an advantage in 14 of those cases. The old score gave full credit even when the response skipped that advantage.

The new task starts with Python's verified choice and the runner-up. It asks for one comparison metric. A higher remaining bank, better form, higher season xG or more season points qualifies only when the runner-up strictly beats the choice on that measure. If none qualifies, Python explains the projected lead or tie. A sole eligible player gets a separate message. All numbers, names and comparisons shown to the user come from the checked snapshot.

For live advice, Python handles single answers for both the teacher and the new student adapters. If several qualify, direct teacher mode shows Qwen3.8-27B the verified options in two orders. It must return the same valid metric twice. A disagreement or rejected response uses a fixed rule that checks bank, form, xG and season points in that order. This priority is a design choice. The dashboard identifies rule-based comparisons separately. No language model can change the selected transfer, captain, hit or cash balance.

## Teacher audit

The original and revised runs used the same 24 simulated GW6 cases and Ollama model digest. The revised system returned a supported comparison in 24/24 cases, including all 14 opportunities to explain an advantage. Only six had multiple valid advantages. This is a measure of the combined verification and selection process. The teacher receives a list of verified metrics.

On the 47 later test cases with several valid advantages, all answers in each order were supported. The teacher retained the same preference in 29 cases and switched in 18. That finding motivated the two-order safeguard. The order test measures consistency. It cannot establish what a manager would find most useful.

## Training and evaluation

The generator removes duplicate student prompts and rejects overlapping forecast windows. The 500 training examples use GW6–9 and end before GW10. The 50 validation prompts start at GW10. The 100 evaluation prompts come from GW14 and GW15. Each split contains repeated players and pairings. There are 70 distinct ordered pairs in training, 22 in validation and 32 in evaluation. Three test pairs also appear in training. The separate 1,000-case challenge was untouched.

The student sees the forecast horizon and two player cards without the teacher's list of eligible metrics. Its entire target is a one-field JSON object. Python independently checks the response against both rows. Any supported advantage earns credit. Raw scores exclude rule fallbacks. The validation files use a fixed valid target for reporting loss, so loss can penalise a different valid choice.

- **Rule labels** use the fixed priority throughout.
- **One teacher pass** uses the 27B model on 269 cases with multiple choices. Python handles the other 231. All teacher answers passed the factual check and 149 labels differed from the fixed priority.
- **Two teacher passes** require the same supported metric after reversing the list. Disagreements use the fixed priority. This extension was designed after inspecting order sensitivity on the evaluation cases. Treat its comparison on those cases as exploratory.

Each adapter uses the same pinned Qwen3.5-4B quantised base, rank-8 LoRA configuration, seed, prompt masking, batch size one and 100 updates from the 500-example pool. This is a partial training run. Student evaluation uses the same 100 prompts and a 24-token output limit. All measurements concern selecting evidence for a verified recommendation. They do not measure football forecasting skill, independent transfer legality or free-form reasoning.

## First comparison

| 4B model | Supported / 100 | No advantage / 25 | One advantage / 28 | Multiple advantages / 47 | Unseen pairs / 65 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Untuned | 52 | 1 | 16 | 35 | 39 |
| Trained on fixed priority | 83 | 14 | 23 | 46 | 56 |
| Trained on one teacher pass | 88 | 25 | 19 | 44 | 55 |
| Trained with agreement in both orders | 91 | 24 | 21 | 46 | 56 |

The two-order adapter improved 14 answers and lost six compared with the fixed-priority adapter. Its strongest improvement was identifying when the alternative had no advantage. Both answered 46 of the 47 multi-option cases correctly. On the 29 cases where the teacher itself was consistent, the two-order adapter matched its preference 24 times, compared with 16 for the rule-trained adapter. Agreement is a measure of imitation. It does not establish a manager's preferred trade-off. Python can always choose a supported metric using the fixed rule directly.

## Protecting metric coverage

Among 269 training comparisons with multiple choices, the 27B model agreed across both orders on 185. The fixed fallback for the remaining 84 left zero training labels for xG. An additional dataset preserves all 185 agreed labels and the 231 forced answers. It uses training counts alone to choose the least represented **supported** metric for the 84 disagreements. This changed 83 labels, producing 189 bank, 156 season points, 74 projection, 53 form and 28 xG targets. No additional teacher calls were needed.

The extra adapter uses the same 100 updates and is evaluated on a later GW16 sample. The 100 prompts are distinct from all earlier student prompts and represent 38 ordered pairs. No final football outcomes enter the scoring. The test asks which statements are supported by the supplied cards. This gameweek contains no examples where xG is the sole valid advantage, so it cannot establish a fix for that specific failure.

## Later GW16 check

[Raw aggregate scores and snapshot hash](teacher-holdout.json) · [Earlier paired scores](teacher.json)

| 4B model | Supported / 100 | Several valid choices / 41 | Form alone / 28 |
| --- | ---: | ---: | ---: |
| Untuned | 81 | 34 | 28 |
| Fixed priority | 86 | 41 | 28 |
| One teacher pass | 65 | 31 | 4 |
| Agreement in both orders | 94 | 38 | 25 |
| Greater metric coverage | 60 | 28 | 2 |

**Use the two-order teacher when collecting preferences. Keep the rule available for live advice.** The two-order student had the highest raw validity on both samples. On GW16 it corrected 14 answers and lost six relative to rule training. The rule-trained student did better on the subset where several advantages were available. In live use Python handles the 59 single-answer cases directly. Within the other 41 cases, three responses from the two-order student would require a rule fallback. All options in that subset are factual, and these scores cannot determine which option a user would prefer.

The coverage experiment remains research-only. More examples of a metric in the full dataset did not guarantee better behaviour in a short run. The 500-example one-pass and additional datasets differed on 45 labels. Reconstructing the local seed-42 permutation gives only four changed labels in the first 100 updates. Their saved weights were identical through the checkpoint at update 70 and different at update 80. These short, single-seed runs are insufficient to isolate the effect of label prevalence. Reserve additional gameweeks for independent checks before promoting any adapter.

## Reproduce locally

With the original 2026/27 captures, Ollama model and MLX weights available, run from the repository root with the virtual environment active.

```bash
bash scripts/teacher_comparison.sh --holdout
python -m src.web.run --model mlx --adapter adapters/stable-tradeoff --port 8767
```

The script verifies matching datasets and adapter sources before reusing them. The optional GW16 step uses the latest local capture for that week. Compare its raw hash with the report for an exact replay. A second run with the same files reproduced both aggregate exports byte for byte using cached responses. Scripts keep candidates, synthetic training records and weights under ignored local directories. The original pilot commands and adapters remain separate.
