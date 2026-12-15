# Follow-up experiments · 14 December 2026

[Aggregate results, model versions and fold hashes](improvements.json) · [Original pilot](results.md) · [Status](../PROGRESS.md)

Keep Python in control of transfers, arithmetic and explanations that require calculations. Use the simple projection for now. More accurate average player predictions did not consistently translate into better decisions. The data spans part of one season and the same football results recur across many simulated squads.

## Forecasts and transfer value

For each starting squad, pick the incoming player using the method in the table. Select legal XIs and captains for the move and the hold using the same baseline forecast. Freeze those decisions before scoring against final outcomes and subtract four points per excess transfer. The comparison isolates incoming-player selection. It excludes automatic substitutions, vice captains and chips. These are simulated squads with a specified sale.

| Method | One-week player RMSE | One-week gain vs hold | Four-week player RMSE | Four-week gain vs hold |
| --- | ---: | ---: | ---: | ---: |
| Current projection | 2.416 | +3.559 | 6.056 | +6.525 |
| Poisson events | 2.421 | +1.887 | 6.061 | +4.525 |
| Ridge | 2.405 | +1.981 | 6.331 | +2.375 |
| Boosted trees | 2.434 | +1.262 | 5.802 | +3.725 |
| Position-specific ridge | 2.426 | +3.134 | 6.325 | +4.612 |
| Regression ensemble | 2.392 | +1.397 | 5.885 | +1.788 |
| Season points | — | +2.309 | — | +6.763 |
| Form | — | +2.606 | — | +3.025 |

One-week results cover 320 scenarios across GW7–14. Four-week results cover 80 scenarios starting in GW10 and GW11. Those windows share three weeks. RMSE averages per-week errors on selectable players. Season points and form are ranking rules with different scales. The partial Poisson model covers appearances, goals, assists, clean sheets and goals conceded. It omits saves, cards, bonus and defensive contribution scoring. [Official scoring guide](https://www.premierleague.com/en/news/2174909/fpl-basics-explained-scoring-points)

- **Availability** · Dated news takes priority where supported. Without dates, the remaining absence probability halves each week for doubts and every three weeks for injuries. Undated suspensions affect the next round. These are assumptions. For the same four-week purchases, switching from fixed availability to recovery changed projected gain from +18.318 to +17.786 and realised gain from +6.850 to +6.525. Mean absolute error rose from 13.816 to 13.863. Recovery remains unproven.
- **Minutes** · Average absolute error was 13.03 minutes across GW6–14 including unused players. Start, substitute and 60-minute Brier scores were 0.0898, 0.0935 and 0.0931. Recent observations are weighted toward the latest match and shrunk toward season usage. Turnarounds under four days apply a 5% reduction. These diagnostics are separate from the dashboard's points calculation.
- **History** · Use up to five previous completed single-fixture weeks from the prior eight. Exclude unfinished, missing, blank and double weeks from these rates. Forecasts include scheduled double and blank weeks. Earlier results were retrieved later and could contain corrections made after a historical deadline.
- **Non-penalty xG** · The optional [pinned FPL Core Insights revision](https://github.com/olbauday/FPL-Core-Insights/tree/4c9061f059fe77e327163fa10f4736cca7c32bb7/data/2026-2027) supplies shot values. Sum identified shots excluding penalties. Require an FPL player ID, a unique fixture mapping and matching per-player shot counts. Exclude data published after the snapshot and leave unresolved values missing. GW16 had 259 usable rates among 398 players with recent xG. These provider-specific values appear only in comparisons. Updating the pinned source requires a fresh coverage audit.
- **Risk** · A one-week simulation sampled 2,000 historical errors per case, drawing a prior completed gameweek and then a similar projected gain. Across GW10–14, the probability of beating hold scored 0.2512 Brier versus 0.2583 using the prior win frequency. The nominal 80% range covered 72.5% of 200 cases. On the 160 cases with earlier calibration data, widening the range by an average 1.923 points raised coverage from 70.625% to 76.875%. These diagnostics remain experimental.

## Strategies

The three-policy replay across GW6–14 scored 394 for projection, 380 for form and 349 for total points. A separate tournament started from a common GW10 squad after warming up the historical models. Over GW10–14 the boosted model scored 163, projection 155, risk 155, MLX-assisted 155, form 144, the three-week planner 138 and total points 133. Each manager could use one free move per week. The 4B model selected a valid option on all five occasions. A malformed answer would have held. Five decisions offer little evidence of an advantage.

Live decisions are stored separately. The local simulation uses the [transfer rules](https://www.premierleague.com/en/news/2174907/fpl-basics-explained-how-to-make-transfers) including a five-transfer cap and half of positive price changes rounded down. The dashboard's rolling planner separately supports a user-selected [2026/27 chip](https://www.premierleague.com/en/news/4679879/whats-happening-with-fpl-chips-in-202627) and [saved transfers](https://fantasy.premierleague.com/help/faqs). It compares two starting schedules using fixed projections. It cannot guarantee the best possible sequence. Its hold comparison uses no chips, so the gain includes chip value.

## Language models

The independent synthetic suite has 1,000 distinct prompts, 18 templates and 2,026 distinct fictional names. The generator is separate from training. Tests recompute each reference answer. These tasks assess specific skills and do not measure generalisation to a new real season.

Each model received the same stratified 100 prompts with a 16-token output limit. The remaining 900 were held back. Strict matches require a single exact answer after stripping whitespace. The diagnostic, added after inspecting format failures, also checks the first line or a single JSON field. It can overlook contradictory text. A response may be truncated before an answer. The rows differ in model family, quantisation, runtime and template, so they cannot isolate the effect of size.

| Local model | Strict / 100 | Valid format / 100 | Diagnostic / 100 | Replies/s | Peak MLX MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5 0.8B | 1 | 60 | 16 | 21.51 | 954 |
| Qwen3.5 2B | 0 | 11 | 21 | 8.38 | 1,820 |
| Qwen3.5 4B | 24 | 100 | 24 | 6.99 | 2,835 |
| Qwen2.5 7B | 3 | 47 | 3 | 2.91 | 4,444 |
| Qwen2.5 14B | 0 | 0 | 4 | 1.22 | 8,311 |
| Qwen3.8 27B via Ollama | 39 | 100 | 39 | 1.38 | — |

Timing counts response calls including any first-call warm-up. MLX peak memory excludes the separate Ollama server. Energy was not measured. A separate 20-prompt test allowed the 4B model 128 tokens of original prose. It named the right winner 19 times, cited the correct pair 11 times, supplied the correct gap six times and the correct bank eight times. No reply passed all numeric and formatting checks. The checker cannot establish the truth of arbitrary prose. Keep free-text outputs in research logs. Before further tuning, fix the evaluation contract, reserve independent cases and require paired gains with no regression on legality or arithmetic.

## Reproduction

Use the [setup instructions](../README.md) and the same snapshot hashes. Newly finalised weeks will extend the replay. The following commands leave the original pilot report intact.

```bash
python -m src.ingest.verify
python -m src.forecast.audit
python -m src.backtesting.run --horizon 1
python -m src.backtesting.run --horizon 4
python -m src.backtesting.risk
python -m src.backtesting.league replay
python -m src.eval.challenge
```

The following additional runs require the checkpoints named in [the runner](../src/eval/scale.py) to be cached locally. They run one model at a time. The aggregate export requires all six logs.

```bash
python -m src.backtesting.tournament
python -m src.eval.reasoning
for size in 0.8 2 4 7 14 27; do python -m src.eval.scale "$size"; done
python -m src.eval.improvements
```
