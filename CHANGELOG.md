# Changelog

## 0.2.0 · 25 December 2026

### Installation and deployment

- Add a [private deployment guide](docs/deployment.md) and a Linux user service. The planner stays on loopback. Browser requests include the snapshot identifier so a server restart with different data prompts a reload.
- Add `python scripts/release.py --clean` to reject dirty checkouts and untracked archive entries for publication. Local candidate builds still work without Git.
- Update Requests to 2.34.2, pytest to 9.0.3 and Transformers to 5.25.0. Align NumPy and SciPy with the environment that trained the saved forecasts. The frozen evaluation protocol is unchanged.

### Transfer planner

- Select [Recommend chips](docs/planner.md#automatic-chip-strategy) to plan chip weeks, transfers and captaincy together. Check used chips in the squad form. The dashboard compares the result with a separately optimised no-chip plan and flags incomplete searches. The adjustable 8-point value for saving each chip is a heuristic. It drops to zero for chips expiring within the window.
- Value a saved free transfer (1.5 points) and count each later week 10% less when choosing a plan. The planner now rolls a transfer when the best move gains less than a saved transfer is worth, and longer horizons no longer inflate the case for hits. Reported projections stay undiscounted. Set `ft_value` and `decay` in API requests, or `--ft-value` and `--decay` on the timeline command. The solver library defaults to neutral values (0 and 1) for older replays. Individual experiments can set their own values.
- Plan every week of the window in one optimisation by default. In the earlier GW17 benchmark without automatic chip selection, joint planning took a median 0.4 s against 7.8 s for four gameweeks, and its plans were at least as good on the planner's objective in all 28 benchmark cases. In a closed-loop replay of GW7–15, realised points were indistinguishable from week-by-week planning. It covers up to eight gameweeks, and on a time limit it keeps the best plan found and says it is unproven. Tick "Also run the week-by-week planner" to compare both, or pass `planner` (`joint`, `rolling` or `best`) in API requests and on the timeline command.
- The dashboard leads with this gameweek's gain over holding. The window total is labelled with its horizon, transfer count and hits. With no transfer, the headline says "Save your free transfer" when one is banked.

### Research tools

- Add [Model analytics](docs/experiments.md#phase-2-and-model-analytics) at `/analytics`. Compare ten forecasts and a hold strategy, inspect simulated transfers and captains, filter player rankings and review the separate forward test.
- Complete the opponent-adjusted formula with recent playing time. Compare three fixed blends and a blend fitted only on earlier forecasts. The planner and frozen forward policies are unchanged.
- [Compare one-week and four-week planning](docs/experiments.md#four-gameweek-forecasts) using forecasts trained separately for each lead. The optional forward test saves decisions before each deadline and scores them when results are final. Run `python -m src.forecast.season compare` to refresh older one-week models after the shared input code changes.
- [Replay four forecasting methods](docs/experiments.md#simulated-forecast-league) on matched squads with the same transfer optimiser. Run `python -m src.forecast.season compare` before `python -m src.backtesting.forecast_league`.
- Compare the original formula, a fixture adjustment based on opponent xG and xGC, direct boosted trees and a two-stage model for appearance probability and points given an appearance. Run `python -m src.forecast.season compare` to regenerate the [results and paired gameweek intervals](docs/points-2025.json). Recent minutes now use matches played and record fallback reasons. Retrain older models for feature version 2.
- Allow experiment logging on platforms without the Python `resource` module. Peak memory is recorded as unavailable there.
- Train a gradient-boosted player points model on dated 2025/26 inputs. Compare weekly forecasts with the existing formula and export rankings for a saved 2026/27 capture. See [training instructions](docs/experiments.md#train-on-202526).
- Closed-loop replay (`python -m src.backtesting.closed_loop`) runs a policy week by week with selling prices, free transfers and the squad rolled forward, then scores the pre-deadline XI and captain. It reports actual points and a lower-variance expected-points target (luck in goals, assists and clean sheets replaced by xG, xA and xGC), paired differences between policies with intervals over gameweeks, and how many gameweeks 80% power would need.

## 0.1.0 · Initial source release candidate · 15 December 2026

### Transfer planner

- Choose transfers or holds automatically over one to eight gameweeks. Review the weekly XI, captain, bench, bank, transfer allowance and points hits.
- Compare a specific sale, inspect fixtures and minutes, and explore chip weeks, price changes and joint search.
- Edit or save squads locally and import public picks from the last deadline. No account login or transfer submission.
- Start offline with `python -m src.web.run --demo` using the [planner dependencies](requirements/planner.txt).

### Research tools

- Capture and verify dated snapshots, replay simulated squads, compare forecast models and track local experiments.
- Compare rule-based explanations with local Ollama or MLX models and validate the facts they select. See the [pilot](docs/results.md), [teacher experiment](docs/teacher.md) and [replication](docs/validation.md).
- Reserve GW20–23 for a future comparison. Source releases exclude captured data, personal squads, trained weights and raw logs.

### Known limitations

Manual shortlist selection and follow-up answers can diverge. Check used chips after reloading a squad. The planner omits auto-subs and vice-captain fallback. The [roadmap](ROADMAP.md) describes fixes and verification criteria.

This candidate includes the original 14 December implementation (`c6272de`) and subsequent work. See [project status](PROGRESS.md) for local verification and publication status.
