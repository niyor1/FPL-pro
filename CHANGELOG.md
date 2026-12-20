# Changelog

## Unreleased

### Transfer planner

- Value a saved free transfer (1.5 points) and count each later week 10% less when choosing a plan. The planner now rolls a transfer when the best move gains less than a saved transfer is worth, and longer horizons no longer inflate the case for hits. Reported projections stay undiscounted. Set `ft_value` and `decay` in API requests, or `--ft-value` and `--decay` on the timeline command. Research and backtesting code keeps the neutral values (0 and 1), so published results reproduce.
- The dashboard leads with this gameweek's gain over holding. The window total is labelled with its horizon, transfer count and hits. With no transfer, the headline says "Save your free transfer" when one is banked.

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
