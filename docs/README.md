# Documentation

| Goal | Start here |
| --- | --- |
| Launch the offline demo or use public data | [Quick start](../README.md#start-here) |
| Run privately over SSH or as a Linux service | [Deployment guide](deployment.md) |
| Compare transfers, use the command line or troubleshoot | [Planner guide](planner.md) |
| Understand the evidence and its limits | [Validation report](validation.md) · [Recent experiments](experiments.md#phase-2-and-model-analytics) |
| Reproduce data processing, backtests or local training | [Experiments](experiments.md) |
| Run tests or prepare a source release | [Contributing](../CONTRIBUTING.md) · [Release procedure](releasing.md) |
| See what comes next | [Status](../PROGRESS.md) · [Roadmap](../ROADMAP.md) |

## Research record

Read the [related projects and documentation](related-work.md) for design context. The reports below describe successive experiments. Each links to the available aggregate data.

1. [Pilot](results.md) covers transfer legality, arithmetic and model evidence.
2. [Forecast and planning experiments](improvements.md) cover player availability, uncertainty and early replays.
3. [Teacher experiment](teacher.md) compares training labels from rules and the existing teacher.
4. [Offline audit](offline-evaluation.md) checks overlap, repeated comparisons and fallback behaviour.
5. [Validation](validation.md) covers replication across seeds, seven policies and prospective evaluation.
6. [Player points comparison](experiments.md#paired-comparison) compares four one-week forecasts with [aggregate results and intervals](points-2025.json).
7. [Simulated forecast league](experiments.md#simulated-forecast-league) compares transfers, lineups and captaincy across matched starting squads.
8. [Four-gameweek forecasts](experiments.md#four-gameweek-forecasts) compare direct ML with the fixture-adjusted formula and describe the local forward test.
9. [Phase 2 and model analytics](experiments.md#phase-2-and-model-analytics) cover the minutes formula, four ensembles, player rankings and simulated squad decisions.

## Historical notes

The [initial project review](project-review.md), [engineering review](engineering-review.md) and [implementation log](archive/progress-2026-12-15.md) describe earlier working trees. Use the current guides for installation and the [changelog](../CHANGELOG.md) for release scope.
