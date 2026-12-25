# Data and experiments

[Planner guide](planner.md) · [Results and limitations](validation.md) · [Research background](related-work.md)

## Environment

Start with the [Python 3.12 environment](../README.md#start-here). For matching, replays and statistical models, install `python -m pip install -r requirements/research.txt`. For the full Apple Silicon experiments use a separate environment from the repository root.

```bash
python3.12 -m venv .venv-mlx
source .venv-mlx/bin/activate
python -m pip install -r requirements.lock
python -m pip check
```

The [lock file](../requirements.lock) pins the full Python environment. [Direct requirements](../requirements.txt) are for resolving that environment again. The archive omits local captures, raw model replies, weights, trained adapters and the simulation ledger. Some historical results require the original inputs. Check the hashes in the reports before comparing runs.

## Train on 2025/26

Run from the project root with the Python 3.12 environment activated. Training uses the CPU and downloads about 175 MB on the first run. It works independently of the dashboard, LLMs and local 2026/27 data.

```bash
python -m pip install -r requirements/research.txt
python -m src.forecast.season train
```

The [training command](../src/forecast/season.py) fits gradient-boosted trees to predict next-gameweek FPL points. It first trains on GW2–10 and predicts GW11. It then adds one completed week and repeats through GW38. Each forecast in `outputs/points-2025/walk-forward.json` comes from a model fitted on earlier weeks. The final fit uses GW2–38 and writes `models/points-2025.joblib`. Only load models you trained locally. Keep the training and prediction environments consistent. A NumPy 2 model can fail to load in NumPy 1 with an unknown BitGenerator error. Use the original training environment for a frozen forward test.

With saved 2026/27 captures, run either command independently after training.

```bash
python -m src.forecast.season predict
python -m src.forecast.season evaluate
```

- `predict` reads the latest local 2026/27 capture and writes player rankings, availability, fixture counts, minutes fallbacks and all four forecasts to `outputs/points-2025/2026-gwN.json`. The list is sorted by direct boosted points. Each player also has `p_play`, `points_if_play` and the resulting `two_stage` estimate. Check the capture time and deadline. Refresh with `python -m src.ingest.run` when needed.
- `evaluate` requires captures and completed results for GW7–15 and uses GW6 for recent minutes when present. It scores the frozen 2025/26 fit without retraining and writes `outputs/points-2025/retrospective.json`. See [historical replay](#data-and-historical-replay) for data setup. These weeks have been used in earlier project research.

Run `python -m src.forecast.season compare` to retrain, run both evaluations and regenerate the [aggregate results](points-2025.json). It replaces the local model and both evaluation reports. The public summary includes input fingerprints, settings, sample counts, weekly results and paired confidence intervals. Player rows and weights stay local. Reproducing the 2026/27 numbers requires the same captures and results listed by digest in `retrospective_inputs`.

### Data and limits

The [manifest](../configs/deadlines-2025.json) pins the last [FPL-Core-Insights](https://github.com/olbauday/FPL-Core-Insights) Git revision found before each deadline and hashes the files used. The [loader](../src/ingest/deadlines.py) caches them in `data/raw/2025/deadlines/`. Commit times cannot establish the freshness of every news or price update. The final archive supplies labels and audit checks. The loader checks pre-deadline minutes, starts, points, xG, xA and xG conceded against the prior round. GW1 supplies fixture history because its player totals include the previous season.

The dated fixture files need corrections for [GW31](https://www.premierleague.com/en/news/4593685), [GW33](https://www.premierleague.com/en/news/4624106) and [GW36](https://www.premierleague.com/en/news/4637009). Both ML models give blanks zero points. For doubles the direct model averages opponent features, fits average points per match with double weight and multiplies the prediction by two. Of 28,961 player-weeks, 28,552 have fixtures and contribute to fitting. Players who miss a scheduled game stay in the sample.

Inputs include price, position, availability, form, playing time, scoring, venue and team and opponent expected goals. Team totals approximate strength by grouping player statistics by current club, which can misattribute earlier performances after a transfer. We sum players' xG and divide summed xG conceded (xGC) by 11 because a chance is recorded against each player on the pitch.

The [shared feature builder](../src/forecast/season_features.py) divides minutes gained over the last one or three gameweeks by completed team matches in that window. A double with 150 minutes contributes 75 minutes per match. When a window has no matches, history is incomplete, the player changed clubs or the minutes change is implausible, it uses season minutes per team match. Each affected row records a reason per feature. Counts can overlap across features. GW4 and GW5 captures were absent, so the three-week input used the season rate for 1,335 rows in 2026/27 GW7–8. Player identity mismatches stop the run.

Feature version 2 invalidates the original model. Loading also checks a digest of the training and feature sources, input manifest, outcome revision, scikit-learn version and settings. Feature names must match in order before prediction. Rerun training if any check fails.

### Forecast methods

- **Original formula** uses neutral fixture difficulty for 2025/26 because official ratings are missing. It uses captured ratings for 2026/27.
- **Fixture-adjusted formula** changes only the difficulty input, once per fixture. Divide each opponent's cumulative xG and xGC by the corresponding league average per team match. Subtract the second quantity from the first and divide by the opponent's games played plus five. The five extra matches shrink early estimates towards neutral. Add twice this difference to 3 and clamp to 1–5. The dashboard formula then applies its usual 12% adjustment per difficulty step. Zero history gives neutral difficulty. These are fixed assumptions.
- **Boosted trees** retain the original experimental defaults. The squared-error model uses 70 iterations at learning rate 0.06, 10 leaves at most, at least 60 samples per leaf and L2 regularisation of 5. These choices limit tree complexity and shrink updates on one season of data. They were set manually before the initial run without a tuning sweep. Early stopping is disabled to avoid a random internal validation split. Seed 42 and a single training thread support repeatability.
- **Two-stage forecast** multiplies the probability of recording any minutes by expected weekly points given an appearance. A boosted classifier uses the 28,552 scheduled player-weeks. A separate boosted regressor fits the 11,053 with positive minutes, including those scoring zero or negative points. Both use the same tree settings and add fixture count to the original inputs. Each double is one weekly observation for both stages. Blanks receive zero. A zero-minute deduction is possible and is scored in the evaluation, though the model assumes zero expected points for no appearance.

The [historical loader](../src/ingest/deadlines.py) derives appearance labels from changes in cumulative minutes. The 2026/27 evaluation uses final weekly minutes. Neither label enters the prediction inputs. On scheduled player-weeks the appearance Brier score (mean squared probability error) was 0.0656 for GW11–38 and 0.0786 for the following season's GW7–15. In the latter period the mean forecast probability was 46.0% and 45.8% actually appeared. The model assumes the archived availability flags were current at capture time.

### Paired comparison

For players marked selectable and available who had already played this season, lower mean absolute error (MAE) and root mean squared error (RMSE) are better. RMSE gives extra weight to large misses. The last column averages actual points for each method's five highest-ranked players per position per week.

| Evaluation | Method | MAE | RMSE | Points per top pick |
|---|---|---:|---:|---:|
| 2025/26 GW11–38 | Formula, neutral difficulty | 1.712 | 2.688 | 4.30 |
| 2025/26 GW11–38 | Fixture-adjusted formula | 1.703 | 2.676 | 4.48 |
| 2025/26 GW11–38 | Boosted trees | 1.727 | 2.612 | 4.49 |
| 2025/26 GW11–38 | Two-stage | 1.744 | 2.634 | 4.31 |
| 2026/27 GW7–15 | Dashboard formula | 1.766 | 2.698 | 4.37 |
| 2026/27 GW7–15 | Fixture-adjusted formula | 1.769 | 2.699 | 4.32 |
| 2026/27 GW7–15 | Boosted trees | 1.790 | 2.617 | 4.48 |
| 2026/27 GW7–15 | Two-stage | 1.794 | 2.621 | 4.59 |

Each method sees the same dates, players and targets. The [paired bootstrap](../src/forecast/season_report.py) resamples whole gameweeks with replacement 50,000 times using seed 42, with the same draws for all methods. It recomputes pooled errors and points per pick, then takes the 2.5th and 97.5th percentiles of each difference. The 2025/26 comparison covers 10,933 active player-weeks and 560 picks per method. The 2026/27 comparison covers 3,474 and 180 respectively.

In 2025/26, boosted trees gained 0.013 points per pick over the adjusted formula (95% interval −0.30 to +0.32). In 2026/27 they gained 0.111 over the dashboard formula (−0.41 to +0.65). The ML model reduced RMSE in both periods but increased MAE. The intervals describe variation across the observed weeks with fixed forecasts. Adjacent weeks may be correlated, and the nine-week comparison is particularly uncertain.

The `sensitivity` sections rescore the same predictions on GW25–38 and GW9–15 respectively. Excluding the two weeks missing earlier captures reduces the direct model's advantage over the dashboard to 0.057 points per pick. These are retrospective checks. Rankings ignore budgets, hits and captaincy. The dashboard continues to use its existing formula.

### Simulated forecast league

Run both commands from the project root. The second checks the saved forecasts against the comparison report and local capture fingerprints before replaying them.

```bash
python -m src.forecast.season compare
python -m src.backtesting.forecast_league --procs 4
```

The [league](../src/backtesting/forecast_league.py) uses the weekly predictions from the expanding training windows for 2025/26 GW11–38 and the frozen final fit for 2026/27 GW7–15. Each period starts independently. All methods share 16 starting squads selected under £100m using season-to-date points with seeded noise. Each starts with one free transfer. Teams then evolve separately. The hold policy keeps its original players and uses the original formula for its weekly XI and captain.

For each transferring policy the same one-week solver searches the full eligible pool with up to two purchases per deadline. It values a banked transfer at 1.5 points, except in GW38 and immediately before the [2025/26 GW16 top-up](https://www.premierleague.com/en/news/4362102) to five. It carries purchase prices and cash forward. If [a real club move puts a team over the club limit](https://www.premierleague.com/es/news/4573189/what-to-do-with-man-city-players-in-fantasy), the manager can hold, but any trade must restore compliance. The simulator scores actual XI points plus the captain's extra copy less four points per paid transfer. It omits chips, automatic substitutions and vice-captain fallback.

Mean total points after hits across the 16 starts are shown below. Compare methods within a column because the periods cover different numbers of weeks.

| Method | 2025/26 GW11–38 | 2026/27 GW7–15 |
|---|---:|---:|
| Hold original squad | 1,343.6 | 408.4 |
| Original formula | 1,423.9 | 429.6 |
| Fixture-adjusted formula | **1,469.0** | 436.7 |
| Direct boosted trees | 1,453.2 | **456.3** |
| Two-stage forecast | 1,437.4 | 448.1 |

The fixture-adjusted formula gained 45.1 points over the original formula in 2025/26 (95% interval −8.3 to +99.1). Direct boosted trees gained 26.6 points over the original formula in 2026/27 (−27.4 to +83.7). The two-stage forecast trailed the direct model by 15.8 and 8.1 points respectively. All these intervals include zero. The 16 starts share the same gameweek outcomes, and the second period covers only nine previously inspected weeks. The results do not establish a consistent winner.

The [aggregate league report](forecast-league.json) includes average points, captain bonus, transfer counts, hit costs and paired differences. `same_week_gain` compares each week's net score with holding that method's pre-transfer squad and reselecting its XI and captain. Positive transfer weeks count deadlines across all 16 teams. Local `outputs/points-2025/league-YYYY.json` files contain the starts and individual decisions. Intervals resample the shared weekly differences after averaging across starts. They condition on the observed squad paths and do not simulate alternative injury, price or schedule histories.

### Four-gameweek forecasts

With the [research environment](#environment), the 2026/27 captures and final results through GW16, run these commands from the project root.

```bash
python -m src.forecast.horizon compare
python -m src.backtesting.horizon_league --procs 4
python -m src.forecast.horizon predict
```

The first command trains [four direct models](../src/forecast/horizon.py) on 2025/26 and writes forecasts for both periods. Use `train` instead of `compare` for 2025/26 alone. The second command runs the [squad replay](../src/backtesting/horizon_league.py) and updates the [aggregate comparison](horizon.json). The third exports the latest weekly player forecasts and totals to `outputs/horizon/2026-gwN.json`. Models and detailed forecasts stay local. Training replaces `models/horizon-2025.joblib`. Use a separate checkout for model changes during a forward test.

Each model uses the player pool, health flags, recent minutes, prices and team strengths known at one deadline. Only target fixtures move forward. The formula applies its existing recovery assumptions and the fixture adjustment for each target week. The trees learn separately for each lead with the same settings as the one-week model. The training counts are 28,552, 27,795, 27,204 and 26,372 scheduled player-weeks. Windows shorten at GW38.

The [additional 105 fixture files](../configs/horizon-2025.json) come from the [same pinned revisions](../configs/deadlines-2025.json) as the players. Later deadlines can contain rescheduling information unavailable at earlier deadlines. We use the schedule on file at forecast time, including its omissions. The current deadline's verified fixtures take precedence over stale duplicates in later files, including three matches moved into GW33 that still appeared in GW34. The archive cannot guarantee every announcement was reflected immediately.

The 2025/26 replay fits each model using only targets completed before the decision. For example, forecasts made at GW8 for GW11 first become training examples at GW12. The 2026/27 replay uses fixed 2025/26 models. We score complete four-week totals for players available, selectable and with prior minutes at the initial deadline. Mean absolute error fell from 4.74 for the adjusted formula to 4.63 for direct ML on 9,672 overlapping player windows in 2025/26, and from 4.81 to 4.68 on 2,698 in 2026/27. Windows share results and are correlated.

#### Squad results

The simulation uses the [same rules and 16 matched starts](#simulated-forecast-league) within each period. The solver chooses up to two transfers now and projects an XI and captain for each remaining week with that squad. Each successive week carries 90% of the previous week's weight. Only today's moves, lineup and captain count. Each method replans at the next deadline. Scores below are mean cumulative points after hits.

| Forecast and planning window | 2025/26 GW11–38 | 2026/27 GW7–16 |
|---|---:|---:|
| Hold squad | 1,343.6 | 481.1 |
| Adjusted formula, one week | **1,469.0** | 531.5 |
| Direct ML, one week | 1,453.2 | **545.9** |
| Adjusted formula, four weeks | 1,423.4 | 506.9 |
| Direct ML, four weeks | 1,465.4 | 517.1 |

With four weeks of planning, direct ML gained 42.0 points over the adjusted formula in 2025/26 (paired 95% interval −55.0 to +140.3) and 10.2 in 2026/27 (−67.0 to +88.3). Both intervals include zero. Compared with one-week ML, extending the horizon gained 12.2 points in the first period and lost 28.9 in the second. These are retrospective results. GW16 adds one scored deadline to the earlier comparison.

#### Forward test

The [local forward test](../src/backtesting/horizon_live.py) covers 2026/27 GW17–38. The primary comparison is four-week direct ML minus the four-week adjusted formula in cumulative net points averaged across 16 starts. One-week policies and a hold strategy are controls. The test uses the same solver and scoring conventions as the retrospective replay. No forward week contributes to fitting. The separate GW20–23 explanation evaluation stays locked.

```bash
python -m src.backtesting.horizon_live enable
python -m src.backtesting.horizon_live report
```

Enable the test after training to use the [existing macOS capture job](#optional-macos-capture-job). Keep the Mac awake and logged in during the final hour before each deadline. The first successful freeze for a gameweek is permanent. To freeze earlier, capture with `python -m src.ingest.run` and run `python -m src.backtesting.horizon_live freeze`. Without the scheduled job, refresh final results with `python -m src.ingest.run results --season 2026` before requesting the report.

SQLite stores the forecasts, decisions and timestamps separately from retrospective runs. A change to the model weights or policy sources blocks new decisions under the original protocol. The report in `outputs/horizon/forward.json` lists pending and missed deadlines. A missed week earns no score, and the squad carries forward with its transfer allowance. Use `python -m src.backtesting.horizon_live disable` to stop automatic decisions while preserving the ledger. All squads are simulations.

### Phase 2 and model analytics

Open **Model analytics** from the transfer planner or go to [the local dashboard](http://127.0.0.1:8765/analytics). The [saved results](phase2.json) ship with the demo and require only planner dependencies.

![Historical model comparison and interactive league table](analytics.png)

- **Performance** compares one-week forecasts over the same deadlines. Select a strategy in the league table and use the chart menu to switch between cumulative lead over A, cumulative points, weekly points and mean absolute error. Use the arrow keys on the chart to inspect individual deadlines. The interval below the chart compares the two strategies' total net points regardless of the chart setting.
- **Players** ranks the current capture by any one-week forecast, including the four ensembles. Filter by name, team, position, price or availability. Scroll horizontally for estimated playing time. The four-week view uses the separately trained direct models and the opponent-only formula.
- **Squad replay** shows a simulated team's transfers, captain and XI, plus predicted and actual points for the selected gameweek. The starting squad numbers match across methods within each period.
- **Forward test** reads the [existing frozen decisions](#forward-test). Its five policies are separate from the Phase 2 ranking. New blends have no prospective results yet.

#### Reproduce the dashboard data

Use the research environment and historical inputs described above. For a fresh research checkout, run `python -m src.forecast.season compare` for the saved one-week forecasts and `python -m src.forecast.horizon train` for the multi-week model. During an ongoing forward test keep its existing model and code intact. Run the [Phase 2 comparison](../src/backtesting/phase2_league.py) once, then export rankings and start the dashboard.

```bash
python -m src.backtesting.phase2_league --procs 4
python -m src.forecast.phase2
python -m src.web.run
```

When a new snapshot arrives, rerun only the last two commands after stopping the server. The rankings must match the server's capture and comparison report. Historical player rows and squad decisions stay in `outputs/phase2/`. The web server reads saved data without loading trained models or accepting a file path from the browser. The dashboard does not submit transfers.

#### What changed in the forecasts

The [minutes calculation](../src/forecast/phase2.py) uses up to five prior gameweeks. It takes changes in minutes and starts between consecutive deadline snapshots for single-match weeks, skipping gaps, inconsistent changes, doubles and club changes. The [playing-time profile](../src/forecast/rolling.py) weights recent observations more heavily and shrinks them towards season usage. Starts and substitute appearances are separate and the chance of reaching 60 minutes is estimated from recorded minutes. Recent benchings reduce estimated playing time.

Model B keeps the opponent adjustment, availability factor and form term. It replaces season minutes share with the average of expected minutes divided by 90 and expected appearance points divided by two. The latter uses the probability of playing plus the probability of reaching 60 minutes. This is a heuristic. If usable recent history is absent or the original scoring base is nonpositive, it keeps the previous projection. The minutes-only control applies the same change to A.

E1 averages B and C, E2 averages C and D, and E3 averages B, C and D. E4 fits nonnegative weights summing to one to minimise squared error on available players with previous minutes. It starts with equal weights in GW11, then fits only on earlier out-of-sample weeks before each 2025/26 deadline. The weights fixed for 2026/27 are 19.3% B, 71.2% C and 9.4% D, rounded independently.

#### Results after hits

The [one-week simulation rules](#simulated-forecast-league) and 16 starting squads are identical across strategies. Values are mean cumulative net points within each evaluation period.

| Method | 2025/26 GW11–38 | 2026/27 GW7–15 |
|---|---:|---:|
| Hold squad | 1,343.6 | 408.4 |
| A · Original formula | 1,423.9 | 429.6 |
| Opponent only | 1,469.0 | 436.7 |
| Minutes only | 1,387.1 | 415.6 |
| B · Opponent and minutes | 1,452.3 | 427.1 |
| C · Direct ML | 1,453.2 | 456.3 |
| D · Two-stage ML | 1,437.4 | 448.1 |
| E1 · B and C | 1,462.7 | 431.2 |
| E2 · C and D | **1,475.3** | **465.6** |
| E3 · Equal blend | 1,463.1 | 439.9 |
| E4 · Learned blend | 1,468.3 | 437.9 |

The minutes change reduced the opponent-only formula's scores in both periods. E2 gained 22.1 points over C in 2025/26 (paired 95% interval −36.1 to +78.9) and 9.3 in 2026/27 (−4.9 to +24.6). Both intervals include zero. These comparisons use previously examined gameweeks, with no adjustment for selecting among multiple forecasts. E2 remains a candidate for a new prospective comparison.

## Data and historical replay

```bash
python -m src.ingest.run archive
python -m src.ingest.run results --season 2026
python -m src.ingest.verify
python -m src.backtesting.run --horizon 1
python -m src.backtesting.run --horizon 4
```

- Live data comes from the [official player feed](https://fantasy.premierleague.com/api/bootstrap-static/) and [fixtures](https://fantasy.premierleague.com/api/fixtures/). Expected goals and assists already exist on the player rows. There is no external merge in the default pipeline.
- Archive mode uses a pinned [public snapshot archive](https://github.com/eicyer/fpl-snapshots) for 2026/27 GW6–15 and includes the archive’s preliminary GW16 capture. It chooses the last available capture before each deadline. Results mode downloads only finalised gameweeks for the current season. Save these locally before a season rolls over.
- Raw captures, final outcomes and processed tables are in `data/raw` and `data/processed`. Verification rebuilds every processed table from raw inputs. Backtests train only on earlier completed windows. Each replay saves the evaluated squads, predictions' selected players and outcomes in `outputs/`.
- For a separate source audit, run `python -m src.matching.run players.csv` on a CSV with columns `name,team` using FPL short club codes. Ambiguous and fuzzy matches stay in a review list in `outputs/matches.json`.
- Both pre-deadline inputs and completed outcomes are required to backtest. A new checkout cannot reconstruct private historical selling prices. Historical squads are simulations.

For snapshots from the first pilot, run `python -m src.ingest.verify --upgrade` to add new columns after validating the original fields. The optional `python -m src.ingest.shots` command downloads pinned 2026/27 FPL Core Insights tables. It requires a capture at or after the source revision and completed results. See [coverage and limitations](improvements.md).

### Optional macOS capture job

```bash
python -m src.ingest.schedule
launchctl print gui/$(id -u)/local.fpl-pro.capture
python -m src.ingest.schedule --remove
```

The first command installs a user LaunchAgent. The second inspects it. The third removes it. It checks every ten minutes while logged in and captures when data is six hours old, or 15 minutes old in the final hour. The Mac must be awake and online. Logs go to `outputs/capture.log` and `outputs/capture.err`. It does not run training or collect private squads.

### Local virtual league

Run `python -m src.backtesting.league replay` to score simulated teams across completed gameweeks. To opt into prospective simulation with the capture job, use `python -m src.backtesting.league enable`. A successful scheduled capture in the final hour saves one decision per strategy to SQLite. While the league is enabled, scheduled checks refresh final results even when the next capture is skipped or the season has ended. Keep the Mac awake. If a deadline is missed after the first decision, the job records the gap, carries the squad and transfer allowance forward and leaves that week unscored. Run `python -m src.backtesting.league report` to refresh the table from saved results or `python -m src.backtesting.league disable` to stop simulation. The capture job has its own removal command above. All outputs are local. Run `python -m src.tracking` for recent experiment records.

## Local models

The [configuration](../configs/default.yaml) records Ollama model tags, the pinned MLX revision and the deterministic seed. The pilot used the installed Qwen3.8-27B teacher. The 4B student was Qwen3.5 in both runtimes. Ollama and MLX weights are separate.

For a fresh machine, install [Ollama](https://ollama.com) and obtain the models needed for the chosen experiments. The following commands download several GB each.

```bash
ollama pull qwen3.5:4b
ollama pull qwen3.8:27b
python -c 'from huggingface_hub import snapshot_download; from src.core import CFG; snapshot_download(CFG["student"],revision=CFG["revision"])'
```

MLX loads from the local cache. Use `python -m src.advisor --model mlx` for the untuned model, or `--model ollama` for the local Ollama student. Once the explanation adapter exists, launch the model-assisted dashboard with

```bash
python -m src.web.run --model mlx --adapter adapters/explain
```

The explanation model selects one verified sentence and returns structured numeric evidence. The validator checks the ID, post-transfer balance, season points, form, xG, projected points and the entire sentence. Invalid responses fall back to a template. The model never controls transfer execution.

The [validation guide](validation.md#reproduction) lists local data requirements, evaluation commands and prospective checks.

### Check the saved experiments offline

The [offline evaluation](offline-evaluation.md) compares 900 saved student replies and replays three strategies from 24 matched starting squads. With the original local logs and snapshots, run `python -m src.eval.offline_report`. The [aggregate results](offline-evaluation.json) are readable without any local data or models.

### Use the existing teacher for comparisons

For a verified choice and runner-up the local Qwen3.8-27B can choose which advantage to mention. Use either command below. The web server needs a free port.

```bash
python -m src.advisor --model teacher
python -m src.web.run --model teacher --port 8766
```

Only the two public player cards and the forecast window go into the local comparison prompt. The cards include the remaining bank for each option. Python chooses the players and computes the amounts. If several advantages qualify, the teacher sees those options in two orders. A disagreement or unsupported answer falls back to the first valid metric in bank, form, xG and season points order. With a single valid metric, Python supplies it directly in teacher and student comparison modes. When there is no advantage, the comparison explains the projected lead or tie.

New multi-week datasets rotate all four positions within each gameweek. The original GW6–9 training sample used just one position per week. Reports select the sampling method by matching recorded split hashes. The [original sampler](../src/generation/frozen_scenarios.py) remains pinned for the GW20–23 comparison. Use a separate checkout for new training if you have the original datasets and adapters, so the historical logs and locked weights stay intact.

For local distillation, run `python -m src.generation.tradeoff` after the archive and teacher setup. It creates matched datasets under `data/synthetic/`. The `rule-tradeoff` control uses fixed priorities. Both `stable-tradeoff` and `balanced-tradeoff` keep only teacher preferences that agree in both orders. For disputed cases the former uses the fixed rule and the latter favours underrepresented valid metrics. The optional `--single-pass` flag reproduces the earlier `teacher-tradeoff` experiment. These datasets keep the original pilot separate. Cached replies remain under `outputs/tradeoff/`.

Use `bash scripts/teacher_comparison.sh` to run the [paired experiment](teacher.md) with the locally cached 4B model. It trains separate 100-update adapters, evaluates their unchecked choices and exports the [aggregate report](teacher.json). This needs the 2026/27 archive for GW6–10 and GW14–15. Add `--holdout` to include the coverage experiment and evaluate all models on the latest saved GW16 capture. A newer capture changes the test inputs. Compare the snapshot hashes in [the GW16 report](teacher-holdout.json). The scripts use `--reuse` to check the requested steps, dataset, model, seed and weights against the final numbered checkpoint. New runs also record the completed step and weights hash in `source.json` after successful training. An interrupted training directory is preserved. Move it aside before rerunning. Training examples, logs and weights stay local.

## Reproduce the experiments

Complete the data and model setup first. The arithmetic comparison uses the latest saved pre-deadline GW16 capture. The pilot used a later capture than the archive, so check the snapshot hashes when comparing results.

```bash
python -m src.eval.run mlx --count 60
python -m src.generation.run --count 20
python -m src.train.run --adapter adapters/pilot --iters 20
python -m src.eval.run mlx --adapter adapters/pilot --count 60
python -m benchmarks.run baseline
python -m src.eval.report
```

Run `caffeinate -i bash scripts/experiments.sh` for the complete pilot matrix, including the separate explanation and arithmetic adapters. Run the teacher separately from training on memory-constrained machines. The script does this sequentially. Input-keyed JSONL logs allow resumed inference. Existing adapter directories are protected from accidental overwrite. A partial training directory needs a new path or explicit recovery.

- `src/generation` builds simulated legal scenarios and validated chat JSONL. Training, validation and testing use distinct deadlines.
- `src/train` uses the [MLX LoRA configuration](../configs/lora.yaml). Training masks the prompt, targets the last eight blocks and keeps the base checkpoint frozen.
- `src/eval` scores each attempted answer, including failures. The report verifies paired inputs and exports aggregate results only.
- Local outputs, model weights, adapters, synthetic data and files ending in `.local.json` are ignored by Git. Keep personal squads out of version control.
