# Roadmap

[Current status](PROGRESS.md) · [Release notes](CHANGELOG.md) · [Engineering review](docs/engineering-review.md)

The main goal is to help a manager decide whether a transfer improves their team after hits. Python owns legality and arithmetic. Local language models can explain a verified decision. The planner stays read-only.

Completed items are checked below. Remaining priorities are ordered by dependency and expected effort. The version numbers describe scope and may change.

## 0.1.x · Make saved decisions reliable

- [x] Keep the chart and follow-up answers on the same selected player.
- [x] Preserve dated chip history across imports, exports and the half-season reset.
- [x] Verify completed training steps and final adapter weights before reuse.
- [x] Rotate player positions within each training and test week while preserving the original evaluation.
- [x] Collect final league results even when there is no next deadline.

## 0.2.0 · Prepare the planner and analytics release

- [x] Plan up to eight weeks jointly, value banked transfers and show first-week gain separately from the window total.
- [x] Package aggregate analytics, test snapshot changes and document [private hosting](docs/deployment.md).
- [x] Recommend chip schedules and compare the projected gain with an optimised no-chip plan. Check chip expiry, Free Hit restoration and the GW20 reset.
- [x] Review the archive contents and verify repeatable builds with the [release procedure](docs/releasing.md).
- [ ] Confirm both hosted CI jobs pass on the release commit before tagging it.

## 0.3 · Compare moves on the same basis

- [ ] Backtest the default 8-point value for saving a chip against other values on matched squads. Report the effect on chip timing, unused chips and points after hits.
- [ ] Rank manual replacements by net starting XI and captain gain versus holding. Show individual projections as a separate sort. Reproduce the GW13 reversal from the [audit](docs/engineering-review.md) and verify that charts, explanations and replay use the same decision.
- [ ] Measure direct enumeration for one normal transfer against the solver. Require matching scores, legality and deterministic tie handling on blank weeks, double weeks, budget boundaries and hits before changing the default.
- [ ] Separate browser state, rendering and API calls. Keep the desktop and mobile workflows covered through plan changes, chip scenarios and exports.

## 0.4 · Make replay closer to the game

- [ ] Record when inputs became available. Prove that a late correction cannot silently change an earlier replay.
- [ ] Include data, rules, model and policy versions in saved experiment identities. Rebuild a published table from a recorded run without reusing stale decisions.
- [ ] Score bench order, valid formations, automatic substitutions and vice-captain fallback. Compare with the current scorer on the same squads and report the difference separately.

## Before public hosting

Keep personal deployments on loopback. For multiple users, put the planner behind an authenticated HTTPS service, isolate user requests and limit solver concurrency. Test access control, queue limits and timeouts on the deployment host before opening access.

## Research milestones depend on new evidence

- [ ] **Prospective test.** Keep GW20–23 out of tuning. Preserve the [protocol](configs/final-evaluation.yaml) and [locked files](configs/final-lock.json) separately from future planner changes. After all four eligible captures, report paired raw accuracy, multiple-option decisions and fallback counts. Disclose missing captures.
- [ ] **Usefulness.** Collect blind ratings where two supported explanations differ. Publish ties and rejections. The existing three disagreements cannot support a broad preference claim.
- [ ] **Training decision.** The teacher-trained student passed 236/300 raw checks versus 237/300 for the rule-trained control across three seeds on 100 distinct comparisons. [Replication details](docs/validation.md). Revisit a larger teacher or dataset only if independent ratings identify a useful gap and a repeatable improvement survives held-out checks.
