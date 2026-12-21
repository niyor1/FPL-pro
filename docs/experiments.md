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

The [training command](../src/forecast/season.py) fits gradient-boosted trees to predict next-gameweek FPL points. It first trains on GW2–10 and predicts GW11. It then adds one completed week and repeats through GW38. Each forecast in `outputs/points-2025/walk-forward.json` comes from a model fitted on earlier weeks. The final fit uses GW2–38 and writes `models/points-2025.joblib`. Only load models you trained locally.

With saved 2026/27 captures, run either command independently after training.

```bash
python -m src.forecast.season predict
python -m src.forecast.season evaluate
```

- `predict` reads the latest local 2026/27 capture and writes player rankings, availability, fixture counts and both point estimates to `outputs/points-2025/2026-gwN.json`. Check the capture time and deadline. Refresh with `python -m src.ingest.run` when needed.
- `evaluate` requires captures and completed results for GW7–15 and uses GW6 for recent minutes when present. It scores the frozen 2025/26 fit without retraining and writes `outputs/points-2025/retrospective.json`. See [historical replay](#data-and-historical-replay) for data setup. These weeks have been used in earlier project research.

### Data and limits

The [manifest](../configs/deadlines-2025.json) pins the last [FPL-Core-Insights](https://github.com/olbauday/FPL-Core-Insights) Git revision found before each deadline and hashes the files used. The [loader](../src/ingest/deadlines.py) caches them in `data/raw/2025/deadlines/`. Commit times cannot establish the freshness of every news or price update. The final archive supplies labels and audit checks. The loader checks pre-deadline minutes, starts, points, xG, xA and xG conceded against the prior round. GW1 supplies fixture history because its player totals include the previous season.

The dated fixture files need corrections for [GW31](https://www.premierleague.com/en/news/4593685), [GW33](https://www.premierleague.com/en/news/4624106) and [GW36](https://www.premierleague.com/en/news/4637009). The model gives blanks zero points. For doubles it averages opponent features, fits average points per match with double weight and multiplies the prediction by two. Of 28,961 player-weeks, 28,552 have fixtures and contribute to fitting. Players who miss a scheduled game stay in the sample.

Inputs include price, position, availability, form, playing time, scoring, venue and team and opponent expected goals. Team totals approximate strength by grouping player statistics by current club, which can misattribute earlier performances after a transfer. Missing one- or three-week minutes history falls back to the season average. The baseline uses neutral fixture difficulty for 2025/26 because the archive lacks official ratings. It uses captured difficulty for 2026/27.

### Initial comparison

For players marked selectable and available who had already played this season, lower mean absolute error (MAE) and root mean squared error (RMSE) are better. RMSE gives extra weight to large misses. The last column averages actual points for each method's five highest-ranked players per position per week.

| Evaluation | Method | MAE | RMSE | Points per top pick |
|---|---|---:|---:|---:|
| 2025/26 GW11–38 | Formula, neutral difficulty | 1.712 | 2.688 | 4.30 |
| 2025/26 GW11–38 | Boosted trees | 1.724 | 2.612 | 4.60 |
| 2026/27 GW7–15 | Dashboard formula | 1.766 | 2.698 | 4.37 |
| 2026/27 GW7–15 | Boosted trees | 1.791 | 2.622 | 4.46 |

The experiment measures one-week player forecasts. The rankings ignore squad budgets, hits and captaincy. Nine retrospective weeks give limited evidence of transfer gains. The dashboard continues to use its existing formula.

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
