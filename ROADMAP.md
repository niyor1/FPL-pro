# Roadmap

[Current status](PROGRESS.md) · [Initial release](CHANGELOG.md) · [Engineering review](docs/engineering-review.md)

The main goal is to help a manager decide whether a transfer improves their team after hits. Python owns legality and arithmetic. Local language models can explain a verified decision. The planner stays read-only.

These are proposed priorities, ordered by dependency and expected effort. The version numbers describe scope and may change.

## 0.1.x · Make saved decisions reliable

- [ ] **Keep follow-ups on the selected player.** Select a shortlist row, ask about bank and captain, then switch players by name. The chart, answer and visible player name must follow each change and reset on a new plan.
- [ ] **Preserve chip history.** Round-trip dated chip entries through import, editing and export. Test the GW19/20 boundary, previous Free Hit and duplicate chip rejection. Until then, check the current half’s chip flags after loading a squad.
- [ ] **Detect incomplete training.** Record completed updates and verify adapter hashes before reuse. An interrupted directory must fail with recovery instructions.

## 0.2 · Compare moves on the same basis

- [ ] Rank manual replacements by net starting XI and captain gain versus holding. Show individual projections as a separate sort. Reproduce the GW13 reversal from the [audit](docs/engineering-review.md) and verify that charts, explanations and replay use the same decision.
- [ ] Measure direct enumeration for one normal transfer against the solver. Require matching scores, legality and deterministic tie handling on blank weeks, double weeks, budget boundaries and hits before changing the default.
- [ ] Separate browser state, rendering and API calls. Keep the desktop and mobile workflows covered through plan changes, chip scenarios and exports.

## 0.3 · Make replay closer to the game

- [ ] Collect final results even when there is no next deadline. Record when inputs became available. Prove that a late correction cannot silently change an earlier replay.
- [ ] Include data, rules, model and policy versions in saved experiment identities. Rebuild a published table from a recorded run without reusing stale decisions.
- [ ] Score bench order, valid formations, automatic substitutions and vice-captain fallback. Compare with the current scorer on the same squads and report the difference separately.

## Research milestones depend on new evidence

- [ ] **Prospective test.** Keep GW20–23 out of tuning. Preserve the [protocol](configs/final-evaluation.yaml) and [locked files](configs/final-lock.json) separately from future planner changes. After all four eligible captures, report paired raw accuracy, multiple-option decisions and fallback counts. Disclose missing captures.
- [ ] **Usefulness.** Collect blind ratings where two supported explanations differ. Publish ties and rejections. The existing three disagreements cannot support a broad preference claim.
- [ ] **Training decision.** The teacher-trained student passed 236/300 raw checks versus 237/300 for the rule-trained control across three seeds on 100 distinct comparisons. [Replication details](docs/validation.md). Revisit a larger teacher or dataset only if independent ratings identify a useful gap and a repeatable improvement survives held-out checks.
