# FPL-pro research and design notes

14 December 2026 · Companion to the [repository review](project-review.md)

## The project in one question

**Can a small local model explain a transfer, compare it with an alternative and revise its advice when the evidence changes, while keeping every factual claim traceable to the information available at the deadline?**

This separates three types of correctness. A legal move can be a poor forecast. A strong forecast can be explained with false claims. A good decision can have a bad outcome. Record all three separately.

There are two useful experiments in the [original proposal](../README.md). For the advisor, test the complete system with Python calculating facts and validating the answer. For the learning experiment, let the 4B model emit the values itself and measure what LoRA changes. Keep results from the two experiments separate.

## What to borrow

### 1. Reconstruct what the manager knew

| Source | What it offers | Application to FPL-pro |
| --- | --- | --- |
| [FPL bootstrap](https://fantasy.premierleague.com/api/bootstrap-static/) and [fixtures](https://fantasy.premierleague.com/api/fixtures/) | Player prices, availability, xG, xA, teams, deadlines and schedule | Save immutable raw files together. Key players by season and ID. Record the actual capture time and the target deadline. |
| [eicyer/fpl-snapshots](https://github.com/eicyer/fpl-snapshots) | Timestamped archives of public API responses | Replay recent decisions immediately. Measure the age of each snapshot and collect your own closer to future deadlines. |
| [Vaastav's FPL Historical Dataset](https://github.com/vaastav/Fantasy-Premier-League#xp-column--potential-lookahead-for-ml-models) | Historical player results and an explicit warning about possible lookahead in scraped xP | Use completed match rows for labels and lagged features. Exclude same-week historical xP unless its pre-deadline provenance is verified. |
| [FPL Core Insights](https://github.com/olbauday/FPL-Core-Insights) | Detailed match events, minutes and team strength measures aligned to FPL IDs | Test one additional feature family at a time. Keep it only if it improves later-week results. Check field availability at prediction time. |

Include the season's scoring rules in each experiment. The [Premier League's 2026/27 changes](https://www.premierleague.com/en/news/4679873) describe adjustments to bonus scoring and later finalisation of scores. Keep provisional scores out of the final labels. A missing observation, a player who stayed on the bench and a team with no fixture are distinct cases.

### 2. Predict players separately from choosing transfers

- **[AIrsenal's model guide](https://github.com/alan-turing-institute/AIrsenal/blob/main/docs/how-it-works.md)** breaks the problem into team scoring, the player's share of attacking returns and minutes played. Its [extension guide](https://github.com/alan-turing-institute/AIrsenal/blob/main/docs/adding-a-model.md) makes these components replaceable. Start with a minutes estimate and a fixture-level points forecast that can be swapped out independently. Availability should affect the forecast once.
- **[OpenFPL](https://github.com/daniegr/OpenFPL)** publishes models and sample inference. The [paper](https://arxiv.org/abs/2508.09992) reports prospective 2024/25 evaluation of position-specific ensembles trained on four earlier seasons. It tests one to three gameweeks. FPL-pro's four-week horizon needs its own evidence. Reproducing its input features also requires Understat data, so start with the evaluation method.
- **[Dastan's methodology](https://github.com/qazybekb/smartplayfpl-dastan/blob/main/docs/METHODOLOGY.md)** scores predictions within each gameweek and distinguishes the full player pool from players who actually played substantial minutes. Sum multiple fixtures for one player before scoring a gameweek. Evaluate the pool a manager could buy at the deadline. A retrospective 60-minute subset is useful for diagnosis only.

For a first forecast, compare historical points, form, pre-deadline `ep_next` for one week and a recent-minutes-adjusted points estimate. Add opponent and venue effects next. Preserve individual fixture forecasts so a blank or double gameweek has an explicit explanation. Report error in points and the realised score of the selected player. An accurate prediction for an unused substitute may have little impact on the manager's decision.

### 3. Decide what the transfer is worth

[Open FPL Solver](https://github.com/solioanalytics/open-fpl-solver) takes projections as inputs. Its [multi-period implementation](https://github.com/solioanalytics/open-fpl-solver/blob/main/dev/solver.py#L790-L826) includes point hits, the value of saved transfers, bank value and weighting of later weeks. These are modelling choices. Avoid adopting its numerical defaults without testing them.

For the [current benchmark](../benchmarks/prompt.txt#L81), enumerate replacements for the specified player. Use integer tenths for money. Keep the available-only policy separate from the game's legal constraints. Return the runner-up, the score difference and why leading excluded candidates were rejected.

For general advice, compare the best starting lineup **after the move** with the best lineup **if the manager holds**, using the same assumptions for both. Subtract transfer hits. A replacement projected for 16 points adds only 2 points if the bench alternative would score 14. A four-point hit would turn that into a loss of 2 before any future transfer value. Introduce a multi-week solver when choices interact.

### 4. Explain a decision with evidence

| Reference | Design to adapt |
| --- | --- |
| [FPL Assistant evaluation runner](https://github.com/djstozza/fpl-assistant/blob/main/fpl_assistant/eval/runner.py) | Test whether the right information was obtained separately from whether the answer used it faithfully. Use Python to check numeric and relational claims in FPL-pro. |
| [ToTTo](https://aclanthology.org/2020.emnlp-main.89/) | Give the model a small set of relevant table cells. Keep their source identifiers alongside the generated explanation. |
| [RotoWire-FG](https://aclanthology.org/W19-8639/) | Remove training statements unsupported by the supplied sports table. Injuries, set pieces and fixture claims need their own evidence. |
| [FinQA](https://aclanthology.org/2021.emnlp-main.300/) | Retain checkable calculations. Save bank, selling price, purchase price and result together. Check the operation as well as its final value. |
| [FActScore](https://aclanthology.org/2023.emnlp-main.741/) | Split prose into individual verifiable claims. Check the player, metric, period, unit and scope of every comparison. Score omission separately. |

**Example using the synthetic prompt.** Holt has 67 season points to Lund's 66. Holt costs £0.3m less and leaves £3.8m. Lund has higher season xG, 3.74 against 0.11. A useful explanation acknowledges that trade-off and identifies the ranking criterion. A claim that Holt is projected to win over four weeks requires a separate forecast.

Store a decision record with the snapshot ID, outgoing and incoming IDs, legal alternatives, calculated balance, ranking rule, forecast horizon and evidence references. In [the Ollama request helper](../benchmarks/bench.py), supply a schema through [Ollama's format parameter](https://docs.ollama.com/capabilities/structured-outputs). A valid JSON object can still contain an illegal move. Check the output against the decision record and use a verified template on failure. Log the raw failure separately.

### 5. Test the value of distillation

[Distilling Step-by-Step](https://arxiv.org/abs/2305.02301) provides motivation for studying teacher-generated supervision on smaller models. Its findings do not establish that this FPL task will improve. Compare deterministic training examples with teacher-written explanations at the same dataset size. Use the [MLX LoRA guide](https://github.com/ml-explore/mlx-lm/blob/main/mlx_lm/LORA.md) for dataset layout, adapter training and testing.

Use identical MLX weights, quantisation, prompt, decoding and examples with the adapter disabled and enabled. Keep all variants of a scenario together when splitting data. Use later deadlines for the final test and prevent overlapping four-week outcome windows across splits. Measure unsupported claims, required evidence supplied, correct comparisons, legal moves, valid balances, entirely correct responses and latency. Include malformed outputs and abstentions in the results.

## Small historical check

I inspected 74 paired bootstrap and fixture captures in [archive revision 5f6f332](https://github.com/eicyer/fpl-snapshots/tree/5f6f3325699a0f4ef2ea32cb23016299f48783ee/raw). For each 2026/27 deadline from GW6 to GW15 I selected the latest capture strictly before it. All ten marked the target gameweek as next, matched its deadline and showed no target fixtures started. They were 7.36–18.42 hours old. Late team news could be missing. GW15 was still unconfirmed in the reviewed data.

I borrowed the synthetic example's £9.1m budget and filtered to available midfielders. For each ranking rule, I picked the highest value, breaking ties by lower price and then lower ID. I summed official gameweek points using the event endpoints from [GW6](https://fantasy.premierleague.com/api/event/6/live/) through [GW14](https://fantasy.premierleague.com/api/event/14/live/). I independently checked each result against the change in cumulative points in later snapshots using player codes.

| Starting GW | Season points pick | Next GW | Four GWs | Form and ep_next pick | Next GW | Four GWs |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| 6 | Groß | 6 | 13 | Groß | 6 | 13 |
| 7 | Groß | 5 | 17 | Henderson | 3 | 7 |
| 8 | Groß | 0 | 16 | Henderson | 2 | 6 |
| 9 | Groß | 2 | 18 | Henderson | 0 | 5 |
| 10 | Groß | 10 | 19 | Ayari | 3 | 9 |
| 11 | Groß | 4 | 12 | E.Le Fée | 3 | 4 |
| 12 | Groß | 2 | — | Wirtz | 7 | — |
| 13 | Groß | 3 | — | Wirtz | 10 | — |
| 14 | Groß | 3 | — | Wirtz | 2 | — |
| **Mean per pick** | | **3.89** | **15.83** | | **4.00** | **7.33** |

The one-week column uses nine starts. The four-week column uses six starts and holds each pick for four weeks. Form and `ep_next` chose the same player every time at this budget. The season leader was always Groß. Overlapping windows repeat the same performances. There was no actual manager squad, ownership exclusion, club limit, transfer cost or bench. This checks the data pipeline and illustrates the importance of horizon and comparison group. It cannot establish a winning transfer strategy.

## Suggested first three milestones

1. **Reproducible decision.** In `src/ingest`, `src/optimiser` and `tests`, replay one frozen scenario, enumerate the four legal replacements and verify the budget. Add a no-legal-move case and a selling price different from market price.
2. **Forecast comparison.** Add `src/forecast` and use `src/eval` to replay the same dated squads across different budgets, positions and horizons. Record how often methods pick different players, their paired realised point differences and the number of distinct gameweeks covered.
3. **Grounding experiment.** Compare the template, full prompt, schema-constrained model and fixed-decision explainer on 50–100 cases. Change one fact at a time. A club change can make the leader illegal. A price change may affect only the balance. A row shuffle should leave the answer unchanged. Pilot LoRA only if a measurable error remains.

Use the linked repositories as design references. Check code licences and underlying data terms separately before copying or redistributing material. [Vaastav's licence](https://github.com/vaastav/Fantasy-Premier-League/blob/master/LICENSE) explicitly distinguishes the two.
