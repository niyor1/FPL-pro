# Offline evaluation · 15 December 2026

This is the pre-replication audit. The [subsequent validation](validation.md) includes the reserved-player results and additional training seeds.

**Keep Python responsible for the comparison facts and defer further training.** The student trained on the 27B teacher's consistent preferences had better overall raw scores. On the subset where the app calls a model, it tied the rule-trained student on one sample and needed three additional fallbacks on the other. The next useful comparison is whether users prefer its explanations when several facts qualify.

[Aggregate results](offline-evaluation.json) · [Teacher experiment](teacher.md) · [Roadmap](../ROADMAP.md)

## What did the teacher add?

A pass means the selected comparison follows from the supplied cards. It says nothing about the player's future points or which fact a manager would find most useful. Both students use the same 4B base. The rule-trained student learned from a fixed priority order. The two-order student learned from teacher preferences that agreed when the options were reversed, with rule labels elsewhere.

| Test | Rule-trained raw | Two-order raw | Paired difference, 95% interval | Rule-trained, multiple options | Two-order, multiple options |
|---|---:|---:|---:|---:|---:|
| GW14–15 | 83/100 | 91/100 | +8 pp [−10.84, +23.08] | 46/47 | 46/47 |
| GW16 | 86/100 | 94/100 | +8 pp [−7.69, +28.18] | 41/41 | 38/41 |

The app handles a single valid answer directly in Python. On multiple-option cases it rejects unsupported student output and uses a verified rule. Replaying this path gave 100/100 supported selections for each student on each sample. A fixed Python rule also gets 100/100 by construction. The two-order student's gain came entirely from cases the app already resolves without inference.

The audit rechecked 900 cached outputs against their original prompts, settings, case hashes and published summaries. It also reversed all 200 test shortlists. Both student and teacher prompts stayed identical. Malformed cards, duplicate IDs, non-finite statistics, hidden instructions in card fields and a top choice inconsistent with the ranking fail validation before inference.

### How much independent evidence is there?

All 750 prompts were distinct across training (500), validation (50) and the two test sets (100 each). Only 50 players appeared on the two displayed cards in training. Here, a pair counts once regardless of which player won.

| Test | Distinct pairs | Most frequent pair | Cases with a new pair | Cases with two new players |
|---|---:|---:|---:|---:|
| GW14–15 | 29 | 19/100 | 64/100 | 10/100 |
| GW16 | 35 | 17/100 | 71/100 | 3/100 |

For each sample, we resampled whole pairs 5,000 times with replacement using seed 42. The table reports the difference in supported selections in percentage points, weighted by prompt count, and the 2.5th and 97.5th percentiles. Giving every pair equal weight reduced the leads to 4.15 and 4.97 points. The intervals include zero. Pairs can still share a player or a deadline, so these are descriptive checks on a small sample.

Training labels also varied substantially. The two-order dataset selected bank 271 times and xG zero times in 500 examples. The balanced variant raised xG to 28 and reduced bank to 189, but achieved 60/100 raw on GW16. More balanced labels alone did not improve generalisation here.

## Does the football strategy depend on the starting squad?

We used 24 synthetic squads, seeds 40–63, over the same nine finalised gameweeks, GW6–14. Each policy began with identical players, purchase prices, bank and one free transfer for a given seed. The sampler rotates the position of the initial player needing attention, six starts per position. All decisions were fixed before reading outcomes. Seed 42 reproduced the original totals of 349, 380 and 394.

| Policy | Mean points | Range | Mean if holding | Mean gain | Mean captain bonus | Immediate wins / draws / losses |
|---|---:|---:|---:|---:|---:|---:|
| Season points | 394.58 | 349–452 | 295.00 | +99.58 | 37.58 | 157 / 20 / 39 |
| Form | 381.04 | 337–456 | 289.67 | +91.38 | 47.75 | 150 / 18 / 48 |
| Projection | 403.62 | 352–439 | 302.21 | +101.42 | 46.46 | 165 / 8 / 43 |

Projection finished ahead of season points in 16 of 24 starts and ahead of form in 22. Each policy beat its own no-transfer control on every start. The hold control kept the original squad but reselected the XI and captain each week. An immediate win compares the transfer with skipping only that move from the same current squad. Captain bonus counts the extra copy of the captain's score. Means are rounded independently.

These are one-week decisions with at most one free transfer per deadline. Every policy used all 216 opportunities. There are no chips, hits, automatic substitutions or vice-captain substitutions in this replay. The sampled squads often start with an availability problem. Results describe sensitivity to starting players across the same fixtures and cannot establish season-long superiority.

## Reserved tests and next decision

- **Player coverage.** Generated five fixed batches of 20 comparisons on the original GW16 snapshot. All 200 displayed IDs are distinct and exclude every one of the 131 candidate IDs in the earlier splits. The underlying synthetic squads can reuse players. Each comparison draws two legal alternatives with recorded minutes, so the distribution differs from the normal highest-ranked shortlist. Only 16 cases have multiple valid options. At the time of this audit, no model had been scored on these cases.
- **Future deadlines.** The [evaluation plan](../configs/final-evaluation.yaml) reserves GW20–23, after the longest GW16 forecast window. Use the last verified pre-deadline snapshot per week, 25 distinct comparisons per seed in week order, and keep all four weeks out of tuning. Freeze the two adapters and prompts before opening this test. Report the paired raw difference, multiple-option support and fallback counts even if the results are negative. These deadlines are pending.
- **Training decision.** Before expanding labels or changing teachers, compare the existing adapters on the reserved player sample and collect blinded usefulness ratings on cases with several valid answers. Keep the fixed rule as a control. Require evidence of a usefulness gain without more unsupported responses before increasing training cost.

## Reproduce locally

From the repository root in the [configured environment](experiments.md#environment), run the synthetic tests without private files, downloads or model weights.

```bash
bash scripts/checks.sh
```

The full audit requires the original local experiment files. These include raw and processed 2026/27 snapshots for GW6–16 including the GW16 hash recorded in [the holdout](teacher-holdout.json), final GW6–14 results, all four training datasets and manifests under `data/synthetic/`, and the original response logs and metrics under `outputs/tradeoff/`. A fresh clone includes the aggregate results only.

```bash
python -m src.eval.offline_report
```

This verifies all local snapshots and writes `docs/offline-evaluation.json`, `outputs/paired-league.json` and the cases and manifest under `outputs/reserved/<case hash>/`. The command makes no network requests, runs no models and leaves live league records alone. To run only the historical squad replay with GW6–14 snapshots and outcomes, use `python -m src.backtesting.paired`.
