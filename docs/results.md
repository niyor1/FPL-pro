# FPL-pro pilot results

14 December 2026 · Apple Silicon, Python 3.12 · [Aggregate metrics and model identities](metrics.json)

## Decision

Use the deterministic transfer engine and check claims against the current snapshot. Offer the local model for selecting supporting evidence. **The pilot did not establish a reduction in numeric hallucinations from fine-tuning.** The model already copied the supplied statistics accurately in the main comparison. Ranking and bank calculations were much harder.

## Model experiments

The base checkpoint was mlx-community/Qwen3.5-4B-MLX-4bit at revision `32f3e8ecf65426fc3306969496342d504bfa13f3`. Paired evaluations used identical prompts, candidate rows, chat template, greedy generation, disabled thinking and 128 output tokens. The report builder checks all paired input hashes. Python generated legal shortlists of up to four players and calculated references independently of the language model. Squads were synthetic. Player attributes were real pre-deadline observations.

| Task | Untuned | Adapted | What changed |
| --- | ---: | ---: | --- |
| Rank supplied legal rows and copy the winner, GW14–15 | 51/60 | 49/60 | Two regressions, no improvements |
| Copy a fixed choice, GW14–15 | 20/20 | 20/20 | No change |
| Select an evidence sentence for a fixed choice, GW14–15 | 20/20 | 20/20 | No change |
| Calculate bank, using the row-selection adapter, GW14–15 | 4/20 | 4/20 | One improvement and one regression |
| Calculate bank, using an arithmetic adapter, GW16 | 3/30 | 8/30 | Five improvements, no regressions |

A pass requires exactly the expected JSON keys and types, an eligible ID from the supplied shortlist, the top-ranked choice, correct balance, and exact points, form, xG and projected points for that player. Explanation mode additionally requires a verbatim supported sentence. Output order does not matter. Missing or malformed answers count as failures.

**The distinction between copying and deciding matters.** Both 60-case models copied all 240 numeric evidence fields accurately for the rows they selected. They sometimes selected the wrong row. The average projected gap from the reference rose from 0.196 to 0.253 points. Numeric error excludes the bank, which is measured separately. The arithmetic adapter produced 13 correct balances in 30 cases, up from five. Only eight also satisfied all other checks. The system therefore never delegates the balance calculation to a model.

A 20-case negative control withheld all candidate rows. None of its replies passed. The Ollama Qwen3.5-4B baseline passed 18/20 with and without a schema. The installed Qwen3.8-27B teacher passed 20/20 with a schema. These are diagnostics on a subset, with different runtimes from the paired MLX tests. The template simply renders the reference and passed 60/60 by construction.

### Robustness

For the first 20 cases, reverse the input order and separately remove the leading candidate. Recompute the target after removal. Each original and both variations belong to the same scenario family.

| Model | Original | Reversed | Leader removed | Passed all three |
| --- | ---: | ---: | ---: | ---: |
| MLX base | 19 | 18 | 16 | 14 |
| Selection adapter | 18 | 17 | 18 | 13 |

No model was consistently reliable across these small changes. A verified shortlist narrows the possible mistakes, yet it cannot guarantee a correct selection.

### Full-table prompt

The existing [synthetic benchmark](../benchmarks/prompt.txt) used 3,277 prompt tokens in each Ollama run. With thinking disabled and a 600-token output limit, both responses stopped at the limit. The first declared transfers were invalid. The 4B chose player 125, already owned and unaffordable. The 27B chose player 121, also unaffordable. Decode speeds were about 89 and 50 tokens per second respectively in these single runs.

The deterministic historical ranking selects player 120, leaving 38 tenths. The full-table exercise combines several responsibilities, asks for prose and has a different generation limit. Do not infer that any single prompt change caused the improvement seen on shortlists.

### Training

| Local directory | Training source | Accepted | Updates |
| --- | --- | ---: | ---: |
| adapters/pilot | Teacher, structured row selection | 20/20 | 20 |
| adapters/explain | Teacher, controlled evidence selection | 24/24 | 20 |
| adapters/arithmetic | Programmatically labelled calculations | 500/500 | 50 |

The teacher was the available Qwen3.8-27B model, replacing the originally planned Qwen3.5-27B. Each run used rank 8, scale 16, eight top blocks, a frozen quantised base, prompt masking, batch size one and learning rate 0.00005. The arithmetic pilot took 50 optimisation steps from the 500-example pool. It did not complete a full epoch.

The labels depend on a transparent ranking rule, not hindsight. Training used GW6, validation GW10 and the evaluation deadlines above. With a horizon of at most four gameweeks, the train and validation windows end before the following split. The same prompt family and some players recur. This measures transfer across snapshots only. Statements are selected from verified facts and the experiment does not evaluate unconstrained narrative generation. More synthetic copies of the same evidence have little justification given the observed ceiling. No 10,000-example teacher run was launched.

## Football forecasting

The transparent forecast shrinks minutes share and scoring rate with two prior matches. It weights that estimate 75% and recent form 25%, then applies availability and fixture difficulty per scheduled match. Blanks contribute zero and double gameweeks sum both fixtures. The availability assumption is held constant across the window. These are heuristic assumptions, not calibrated injury probabilities.

For comparison, ridge regression and histogram gradient boosting use position, availability, price, minutes, starts, historical performance, xG, xA, clean sheets, schedule and the transparent estimate. The walk-forward procedure fits only completed earlier windows. It computes RMSE over available players within each gameweek, then averages gameweeks. The selection columns show actual points earned over the horizon by the incoming player, averaged across simulated forced replacements.

| Method | One-week RMSE ↓ | One-week pick ↑ | Four-week RMSE ↓ | Four-week pick ↑ |
| --- | ---: | ---: | ---: | ---: |
| Transparent projection | 2.416 | 4.963 | 6.056 | 16.562 |
| Ridge | 2.375 | 4.869 | 5.822 | 13.062 |
| Gradient boosting | 2.416 | 4.219 | 5.922 | 14.012 |
| Official ep_next | 2.642 | 4.438 | — | — |
| Form | — | 4.438 | — | 14.075 |
| Season points | — | 4.213 | — | 16.125 |

Forty simulated decisions used the same squads across methods at each deadline. There were 320 one-week cases across GW7–14, and 80 four-week cases starting at GW10 and GW11. The latter windows overlap heavily. Several squads chose the same incoming player. This is a small feasibility exercise. It does not demonstrate season-long superiority, points gained against holding, or the performance of the multi-transfer solver. Ridge had lower forecast error while the transparent model picked higher-scoring players on average here.

## Reproducibility and remaining evidence

The [experiment script](../scripts/experiments.sh) runs baseline inference, validated generation, training, paired evaluation and reporting. It reuses matching logs and compatible local adapters. Public captures and raw results stay under data/, model logs and replay details under outputs/, and adapter weights under adapters/. The report includes model identities and capture digests. Newer snapshots may change predictions.

The original architecture and the earlier small historical diagnostic are preserved in the [review](project-review.md) and [related work](related-work.md). They describe the starting point. For the current workflow use the [README](../README.md).

A stronger football claim needs more independent completed gameweeks, including non-overlapping four-week decisions. A stronger language-model claim needs new question families, comparable coverage and independently checked open-ended answers. Neither can be inferred from perfect copying of supplied numbers.
