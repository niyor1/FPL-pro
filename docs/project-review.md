# FPL-pro review and delivery plan

14 December 2026 · Reviewed `main` at `9687ff5` including the local benchmark edits

> Historical design review. The setup, implementation and tests have changed since this assessment. See the [current guide](../README.md) and [validation results](validation.md).

## Recommendation

Build one reliable injury replacement from a saved gameweek snapshot. Let Python decide which moves are legal, calculate the bank and rank candidates under a declared scoring rule. Give the language model a narrower job explaining a verified choice and its trade-offs. Keep the original end-to-end task as a separate experiment measuring what fine-tuning can teach a small model.

The [README](../README.md) asks a useful research question. Can a local 4B model learn to cite supplied statistics accurately while giving sensible transfer advice? The proposed 27B teacher, deterministic checks and MLX LoRA training are plausible tools for that experiment. Three separate questions need separate evidence.

| Question | How to test it |
| --- | --- |
| Can the user make the transfer? | Recompute ownership, position, availability policy, budget and club counts from the squad. |
| Is the recommendation useful? | Compare projected and subsequently realised points with simple strategies on later gameweeks. |
| Is the explanation faithful? | Check each claim against the right player, field, time window and value. Also check comparisons and missing evidence. |

## What exists

The source packages and tests contain empty initialisers. Pytest collected no tests. The data directories are empty. The [working prompt](../benchmarks/prompt.txt) is more detailed than the committed version. The untracked `benchmarks/bench.py` wraps an Ollama request but has no runner, scoring or result storage. No training or evaluation results are present.

The local Python 3.12 environment passes `pip check`, but the former `requirements.txt` pins `huggingface_hub==0.28.1` while the environment uses 2.4.0. A pip dry run failed because the Transformers versions required by the MLX stack need a newer Hub package. A clean-resolution dry run succeeded with that pin omitted. Installation and MLX training still need a fresh-environment test.

The README specifies a 27B teacher. The former `CLAUDE.md` and the old evaluation config refer to 32B. Both generation and training model IDs are unset. Local Ollama listed the intended 4B model and a different 27B model, `qwen3.8:27b`. Pick one teacher explicitly before collecting examples.

## What the benchmark revealed

The [task](../benchmarks/prompt.txt#L81) asks for the most points in the next four gameweeks, then prioritises past total points and form. The supplied table has no future outcomes, fixtures or projection model. For this diagnostic I used highest historical points, breaking ties by form. This tests following a rule. It cannot establish which player will score most.

I enumerated the legal replacements for Omar Easton (130). The available funds are 13 + 78 = 91 in tenths of £1m.

| Incoming player | ID | Past points | Form | Cost | Bank after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Carlos Holt | 120 | 67 | 5.9 | £5.3m | £3.8m |
| Eli Lund | 131 | 66 | 4.9 | £5.6m | £3.5m |
| Theo Dunmore | 127 | 59 | 1.8 | £9.0m | £0.1m |
| Quinn Easton | 124 | 42 | 2.9 | £8.0m | £1.1m |

Holt leads under this rule and brings the MUN count to two. The model's original answer named Rafa Novak (125), already owned and £2.1m over budget. It quoted his 62 points and 8.2 form correctly. A statistic-only score would miss the most important failure.

### Local diagnostic

Ollama 0.40.21, `qwen3.5:4b` Q4_K_M, digest prefix `d8b0f5e9760c`, temperature 0, seed 0, thinking off, context 8,192 and output limit 600 tokens. The working prompt SHA-256 starts with `ad564316de60`. Each cell records the first declared incoming ID and bank in tenths. An asterisk marks a truncated response.

| Scenario | Reference ID / bank | Full table | Only eligible rows in player table |
| --- | --- | --- | --- |
| Working prompt | 120 / 38 | 125 / 46* | 124 / 57 |
| Replace the Eli Lund example with a fictional name | 120 / 38 | 125 / 45 | 127 / 46* |
| Neutral example and Holt moved to CRY, already at three | 131 / 35 | 125 / 45 | 125 / 45 |
| Neutral example and selling price reduced to 75 | 120 / 35 | 125 / 26* | 124 / 57* |

In a separate trial I supplied eligible rows with precomputed balances, specified the ranking rule and requested a JSON object containing the ID, balance, points, form and xG. The model returned the right values in all four cases (original, club change, selling price change, and Holt's points reduced to 57). Every response used Markdown fences and one contained an array. None would pass a strict raw JSON object parser.

These were related variants of one synthetic case, run once each. The compact trial changed several things at once and omitted prose. It motivates testing a simpler interface, without establishing a general improvement or measuring explanation quality.

## Design decisions

- **Start with one source.** The [official FPL feed](https://fantasy.premierleague.com/api/bootstrap-static/) returned 683 rows, all with `expected_goals` and `expected_assists`, on the review date. Nineteen distinct `web_name` values appeared more than once. Key records by season, snapshot and player ID. Only add external matching if a missing feature improves a held-out result.
- **Separate facts from forecasts.** Persist raw data and fixtures before each deadline, with UTC capture time, season, gameweek and content hash. Store later outcomes separately. Keep squad selling prices and bank in integer tenths. The prompt's 15 selling prices all equal current prices, so it cannot catch code using the wrong field.
- **Enumerate first.** A fixed outgoing player and one free transfer need one pass over candidates. Return a reason when no move is possible. Save integer programming for interacting transfers and lineup constraints. Treat the prompt's available-only filter as a strategy choice.
- **Verify at inference too.** Have the explainer select evidence by ID and field. Render amounts and statistics from the snapshot. Validate claims such as “highest” against the eligible pool. Fall back to a deterministic explanation on invalid output. Record failures before fallback to keep model metrics honest.
- **Keep research measurable.** Compare unassisted and assisted models separately. If code inserts every number, the result measures system reliability. To measure learned numeric faithfulness, have the model emit the values in a separate evaluation. Always compare the same MLX checkpoint with adapters off and on, with matching quantisation, prompts and decoding.

## Implementation order

| Stage | Deliverable | Exit criterion |
| --- | --- | --- |
| 1. Reproduce and capture | Resolve dependencies, lock a tested environment, align model IDs, and implement pre-deadline snapshots in `src/ingest`. | Fresh setup succeeds. A saved snapshot replays offline with identical IDs and values. |
| 2. Ship one transfer | Turn the working example into a versioned fixture. Implement enumeration in `src/optimiser`, independent checks in `src/validation` and a template explanation. | Tests recover the four candidates and Holt's £3.8m balance. Cover exact budget, £0.1m short, club cap, duplicate names, owned players, unequal sale and market values, ties and no legal move. |
| 3. Measure the base model | Build `src/eval` before generating training data. Pilot 50–100 varied scenarios. Compare the template, full prompt, constrained selection and explanation of a fixed decision. | Save inputs, model digest, raw outputs, failures and timings. Report legal moves, exact bank, valid format, claim errors, required evidence coverage and fully correct answers over all attempts. |
| 4. Test football value | Once outcomes exist, compare a minutes- and fixture-aware four-gameweek projection with historical points and form baselines. For forced replacements, score the incoming player's points over the same horizon. | Use rolling deadlines and only information available at each deadline. Compare paired realised points across gameweeks and report uncertainty. Keep optimiser score gaps separate from actual points gained. |
| 5. Decide on LoRA | If repeatable errors remain, smoke-test one MLX training step. Generate decisions and facts in code. Use the teacher for explanations, review 20 by hand and log rejection reasons by difficulty. | Freeze later gameweeks and unseen scenario families before training. Keep overlapping outcome windows out of training. Scale only if a small pilot improves a predeclared metric on validation without weakening legality or evidence coverage. Evaluate once on the untouched test set. |

Stages 3 and 4 can proceed independently as results accumulate. For a general transfer advisor, add the option to hold, account for transfer costs and evaluate changes to starting XI points before supporting multiple moves.

**First milestone:** one offline command takes a snapshot and squad, returns every legal replacement with a transparent ranking and explains the top choice with verifiable figures. That gives the project a working advisor and a baseline for deciding whether the planned 10,000 examples are worth generating.
