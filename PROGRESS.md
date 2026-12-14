# Execution record

14 December 2026 · Local checkout, Apple Silicon, Python 3.12

**Current status** — Local planner and experimental pipeline implemented and tested. See [results](docs/results.md), [machine-readable metrics](docs/metrics.json) and [usage](README.md). The chronology below records intermediate stages. The final audit supersedes earlier in-progress entries.

- Reviewed the project brief, design notes, uncommitted benchmark and existing environment. Source and test packages started empty.
- Found cached MLX Qwen3.5-4B weights and Ollama Qwen3.5-4B and Qwen3.8-27B. Use the installed 27B as teacher and identify it in every experiment.
- In progress — resolve conflicting Hub pin and unavailability of a PuLP solver. Then build snapshot ingestion and replay.
- Queue — rules, forecasts, historical evaluation, local advisor, numeric checks, deterministic scenarios, baselines, teacher distillation, MLX adapter training, comparisons, scheduling, documentation and audit.
- Preserve existing benchmark edits. Keep generated datasets, weights and personal squads local.

## Data and runtime

- Resolved the Hub pin, pip check and clean dependency resolution passed. Installed HiGHS and Ruff in the project environment. MLX loaded the cached Qwen3.5-4B checkpoint and generated text.
- Built public ingestion, raw and processed snapshots, archive replay and final outcomes. Verified 10 archive gameweeks (GW6–15), one 683-player live snapshot (GW16) and 14 completed gameweeks. No private account access.
- In progress — rule validation, forecasts and local experiments.

## Optimisation and baseline

- LaunchAgent local.fpl-pro.capture is registered, first run exited 0. Clean Python 3.12 environment installed and passed pip check. Generated requirements.lock.
- One-for-one ranking, squad validation and the HiGHS lineup / captain / hold comparator ran against the live GW16 snapshot. Example squad is fictional.
- Started reproducible structured selection comparisons before training. Untuned MLX student selected the reference row in 19 of the first 20 cases and copied all cited values correctly. Test harder scenarios before scaling.

## Pilot results

- Generated and checked 20 teacher examples on GW6. Separate validation on GW10, evaluation on GW14–15. Completed 20 QLoRA iterations on 8 layers, 0.745M trainable parameters. Local adapter in adapters/pilot.
- Reference selection fully correct on 19/20 untuned and 18/20 tuned. Arithmetic variant 4/20 on both. No evidence to scale the copying task to 10,000 examples. Keep Python responsible for bank and legality.
- Implemented one- and four-week walk-forward backtests including ridge and gradient boosting. 320 and 80 simulated cases respectively. CLI reproduces the synthetic reference and computes hold comparisons.
- Next — benchmark the teacher on the same cases, exercise grounded explanations and the local dashboard, expand tests, and audit.

## Web and evaluation

- Expanded the paired held-out experiment to 60 cases, 51 fully correct without the adapter and 49 with it. On the first 20, the ungrounded negative control had no correct answers, while the 27B teacher scored 20/20 with context. Began a separate controlled evidence sentence experiment.
- Implemented the local app with JSON squad import/export, substitutions, per-week forecasts, hold and lineup comparisons. Chromium verified a move, runner-up selection, two-transfer recalculation, duplicate rejection and 390px mobile layout. Fixed reverse DNS startup, selected-row highlighting and the forced-sale comparison.
- Added matching review utility with conservative normalized club/name matching and manual fuzzy suggestions. First 17 offline tests pass.

## Evidence and arithmetic pilots

- Trained 20 steps on 24 validated teacher-selected evidence records. Both base and adapted MLX models passed 20/20 constrained explanations. A separate arithmetic adapter trained for 50 updates on a dataset of 500 programmatically checked examples. GW16 result improved from 3/30 to 8/30, still unsuitable for computing budgets.
- Re-ran both full-table Ollama models. Both declared infeasible transfers and exhausted the 600-token output budget. Verified all 11 raw/processed snapshot pairs. Results exported to docs/metrics.json.
- Tested the trained MLX explanation adapter from the CLI in the clean environment. Browser model integration initially fell back to the template due to cross-thread MLX execution. Moved loading and inference to one worker and started the browser regression test.

## Final audit · 14 December 2026

| Area | Deliverables and verification |
| --- | --- |
| Setup | Locked working dependencies. Clean Python 3.12 install, pip check, CLI and MLX inference passed. |
| Data | 12 verified snapshot pairs spanning 11 deadlines, including two GW16 captures. Official xG and xA used directly. Public capture LaunchAgent installed and last exit was 0. Results through GW14 confirmed. |
| Recommendations | Single-sale alternatives plus multi-transfer, weekly XI and captain optimisation against holding. Synthetic reference and exhaustive lineup check passed. |
| Forecasting | 320 one-week and 80 four-week simulated decisions scored. Only two four-week starts available under the current walk-forward protocol. |
| Language models | Three QLoRA adapters and 544 validated training examples preserved locally. Training hashes verified. 60 paired selection cases, controlled evidence, arithmetic, negative controls, full-table benchmarks and 20 three-way robustness families recorded. |
| Dashboard | Model-enabled Chromium regression passed after the worker fix. Checked rendered evidence, shortlist selection, multi-transfer recalculation, question handling, squad export/import, mobile width, duplicate rejection and metrics display. |
| Reproduction | scripts/experiments.sh completed end to end reusing matching generation logs and local adapters. Rebuilt metrics successfully. 33 offline tests passed in both environments. Ruff, JavaScript syntax, shell syntax and Git whitespace checks passed. |

### Remaining boundaries

- More independent pre-deadline captures and confirmed outcomes are needed for a defensible season-long performance claim. The installed job continues taking public snapshots while the Mac is awake and logged in. Refresh results with `python -m src.ingest.run results` after finalisation.
- No reduction in copied-statistic error was demonstrated. The control already achieved zero observed errors on that metric. The 10,000-example teacher expansion was conditional on evidence of improvement and was not justified. The adapter for arithmetic improved five cases, yet still failed 22 of 30.
- Evidence selection is deliberately bounded. Arbitrary free-form prose, live team transactions, future transfer sequences and chip strategies are outside the implemented decision engine. The dashboard simulates a squad and uses its startup snapshot.
- Existing working-tree benchmark edits remain intact. All work is local. No commit, push, data publication or manager actions were performed.
