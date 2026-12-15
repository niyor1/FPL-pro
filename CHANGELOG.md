# Changelog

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
