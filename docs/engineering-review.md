# FPL-pro engineering review

15 December 2026 · Working tree based on `c6272de` · [Validation results](validation.md) · [Progress](../PROGRESS.md)

> Historical audit before automatic weekly planning and the release cleanup. File positions refer to that working tree. See the [current priorities](../ROADMAP.md).

**The next release should make the recommended move, the explanation and the backtest answer the same question.** A manager wants to know what changes for their team if they act. The project already has the ingredients to calculate that answer. It currently uses several different definitions of “best” and makes the user reconcile them.

Keep three strengths during cleanup. The [rules](../src/optimiser/rules.py) check transfers independently of the solver. The [advisor](../src/advisor.py) keeps the model away from financial arithmetic and player selection. The [evaluation](validation.md) reports negative findings and compares policies from matched starting squads. These are worth preserving as explicit contracts.

## Findings in priority order

### 1. Preserve a reproducible checkpoint before reorganising files

At review start, 17 tracked paths differed from HEAD and 59 files were untracked, including the workflow, check script, joint planner and evaluation modules. An isolated archive of HEAD passed 33 tests. The working tree passed 109. A collaborator checking out the current commit gets the earlier pilot. A patch made with just `git diff` would omit required imports.

Review the untracked files by purpose, keep local inputs and weights ignored, and record a complete local baseline. Run the checks from a clean export of that candidate. Only split it into smaller commits where each passes independently. Do not mix a package rename with behaviour changes.

The [prospective comparison](../src/eval/prospective.py#L19) hashes seven source files and later reads them by path. Renaming or formatting those files can prevent GW20–23 evaluation. Other dependencies, including the scoring function and runtime environment, are outside that hash. Preserve a runnable copy of the frozen version and its environment with read-only access to the required adapter files and future snapshots. Exercise the readiness check there before changing paths. Keep [the existing lock](../configs/final-lock.json) intact.

### 2. Rank replacements by what they do for the team

[The shortlist](../src/optimiser/rules.py#L84) sorts by individual projected points. [The advisor](../src/advisor.py#L154) then calculates XI gain for only the first ten, and [the dashboard](../src/web/app.js#L605) leads with the first. The separate whole-squad plan can sell someone else entirely. The individual forecast is a legitimate statistic, but a player can score most of their points in weeks when another player would already start or captain.

I compared the individual leader against every eligible same-position replacement on 400 synthetic squads from GW6–15, using 40 cases per deadline and the project's existing scenario seeds. The best XI and captain gain was strictly higher for another player in **13 out of 400 four-week cases**. I found no such differences in the one-week top-ten check. This measures disagreement between projections, with no claim about realised points.

| GW13, selling Wilson, four weeks | Individual forecast | Squad gain over holding |
|---|---:|---:|
| Barry, current headline | 20.677 | +14.174 |
| McBurnie | 20.668 | **+16.060** |

The 0.009-point individual lead reverses into a 1.886-point squad disadvantage. Reproduce with `sample(players, Random("2026-13-23"), 4)` and `advise(snapshot, squad, out, 4)`. For the sweep use `Random(f"2026-{gw}-{n}")` and position `n % 4 + 1` for `n` from 0 to 39.

**Proposed change.** Compute net squad gain for all legal alternatives before truncating. Distinguish the best replacement for the selected sale, the best unrestricted action and holding. Keep individual forecast available as a sort. Explain ties and show how much the choice changes the XI, captain and cash. When the best gain is nonpositive, lead with holding unless the sale is compulsory.

**Integration trap.** [The explanation validator](../src/validation/tradeoff.py#L41) independently reconstructs the forecast ranking. Reordering the UI alone would leave the explanation attached to the wrong objective. Introduce a versioned decision record containing the objective, chosen ID, runner-up ID, weekly lineups, hit and hold comparison. Keep the current explanation task pinned for historical experiments. Add an end-to-end test using the reversal above.

### 3. Fix two dashboard state defects

- **Wrong player in follow-ups.** In Chromium I clicked Rudoni in the second row and asked “Bank?”. The answer gave Gomez's price and bank. [The click handler](../src/web/app.js#L660) updates the chart while [the conversation](../src/web/app.js#L303) keeps its own player. Store one focused player ID per recommendation. Update it from either a chart click or a typed comparison, show the name above the input and reset it on a new result. Test click → bank → captain → typed switch → bank.
- **Lost chip history.** I loaded a squad containing a GW14 Triple Captain entry. Reading the squad back produced no `chip_history` and an empty `used_this_half`. [The timeline](../src/optimiser/timeline.py#L47) accepts dated history, but [the browser conversion](../src/web/app.js#L35) only carries half-season flags and the last Free Hit. Those flags also lack an as-of gameweek. Preserve dated history on import and export, derive flags for the selected deadline, and warn on ambiguous legacy files. Test GW19 → GW20 → GW21 and a consecutive Free Hit across the reset.

### 4. Make the historical evidence precise about time

[Rolling features](../src/forecast/rolling.py#L12) filter earlier fixtures by completion but read the final result file currently on disk. Across GW6–15, all 74 lookups of prior-week result files used files captured after the forecast snapshot. For example, the GW6 capture was on 10 October and the saved GW5 result was retrieved on 14 December. Prior fixtures had been played. This finding does **not** establish that any values changed or that future match results entered the forecasts. It means the exact values available at the deadline cannot be independently demonstrated from those files.

Record event time, retrieval time, source revision and content hash for each feature input. Give reports two explicit modes, historical reconstruction with backfilled outcomes and a strict replay from contemporaneous captures. In strict mode, fail or record a missing feature if the source cannot establish availability. Keep final outcomes available for scoring separately. Test that a late correction cannot change a frozen forecast. [The shot overlay](../src/ingest/shots.py) already has a publication-time guard worth reusing.

### 5. Decouple outcome collection from the next deadline

[The scheduled command](../src/ingest/run.py#L216) reaches league scoring only after a successful new capture. [Normalisation](../src/ingest/run.py#L47) requires exactly one next event. When the feed has no next deadline, including at season end, the scheduled path cannot reach final result collection. The manual results command remains available. A skipped capture or failed freeze can also delay scoring.

Run snapshot capture, decision freeze and final-result collection as independently retryable steps. Keep the last successful time and failure reason for each. Test a finished final round with no next event, a skipped capture, an interrupted write and a repeated run. The final standings should be produced exactly once even if no further transfer decision is possible.

### 6. Make experiment reuse auditable

- [The seven-policy cache](../src/backtesting/extended.py#L109) compares seed, replay digest, model and a manual version. It can reuse old choices after a policy change that leaves these values unchanged. Rescoring checks the stored choices, but cannot establish that the current policy would choose them. Include decision code, solver settings, prompt and inference settings in the cache key. Distinguish explicitly between rescoring saved decisions and regenerating decisions.
- [Training](../src/train/run.py#L29) writes requested iterations to the source manifest before training. [The teacher script](../scripts/teacher_comparison.sh#L16) skips training when the directory exists and checks that manifest. An interrupted run can leave an intermediate adapter with a full-run manifest. Require an atomic completion record with actual final step and weights hash. Test a deliberately interrupted short run. [The replication script](../scripts/replicate.sh) already checks the last checkpoint.
- [The general replay](../src/backtesting/run.py#L160) selects replacements by method but evaluates the resulting lineups using one common projection. This isolates selection quality. [The event benchmark](../src/forecast/events.py) also varies the lineup policy. Label these as separate experiments and never compare their gains as if they estimated the same effect.

## Make the repository easier to maintain

| Area | First change | Completion check |
|---|---|---|
| Installation | Add a `pyproject.toml` with a planner dependency set and optional research, MLX and development dependencies. Keep the existing lock for the frozen run. | The offline example, optimiser tests and dashboard run in an environment without MLX or model weights. |
| Package boundaries | Move the model factory out of [the evaluation runner](../src/eval/run.py). Give the CLI and HTTP server one application service, with model adapters optional. | Importing the planner never imports the research runner. Both entry points return the same decision for a fixture. |
| Rules | Share a single state transition for bank, paid prices, free transfers, chips and next-week ownership across [league](../src/backtesting/league.py), [rolling](../src/optimiser/timeline.py) and [joint](../src/optimiser/joint.py). Keep independent solver constraints and replay checks. | The same action sequence has the same cash, hits and remaining transfers in every replay. |
| Forecasting | Move deterministic XI selection out of `backtesting`. Make source loading explicit at the boundary so a feature builder can consume a fixed bundle without reading local files. | A small saved snapshot and its declared inputs regenerate the same recommendation in a clean directory. |
| Frontend | Split the 847-line browser script by squad state, recommendation, timeline and follow-ups. Use native modules. Keep rendering separate from state transitions. | Browser tests cover the player and chip round trips. No framework migration is needed. |
| Experiments | Give each run a directory containing input hashes, settings, logs, results and completion state. Store only selected, small aggregate releases under `docs/results/`. | A failed experiment cannot overwrite published evidence. A report links back to one immutable run. |
| Documentation | Keep the README focused on setup, one example, limitations and links. Move the original pilot log to a dated archive and label [the first review](project-review.md) as historical. It describes empty packages and references a missing `CLAUDE.md`. | One current results page and one short backlog identify what works, what is experimental and what is waiting for data. |
| CI | Split the 456-line pipeline test file by responsibility. Add synthetic integration tests for ingest → features → decision → outcome and browser → API. Run a portable core job and a separate Apple Silicon model job where available. | A clean checkout exercises the user path without private data. Optional model tests skip with a clear reason. |

**Avoid a wholesale rename now.** Extract one boundary at a time. The first useful shared objects are a dated squad, a proposed action, a checked decision and an experiment manifest. Keep prices as integer tenths and validate them on entry. Only change the `src` package name once the frozen evaluator can run independently.

## Reduce latency before adding infrastructure

[The advisor](../src/advisor.py#L154) calls the hold/optimise comparison twice when a forced sale is available. A single four-week sample executed four solver calls, including the same hold twice. A fixed squad or a specified one-for-one swap only needs deterministic lineup selection.

I timed a no-chip, four-week, at-most-one-transfer search on the 15 December 14:47:10 UTC GW16 capture. Each method used the same projections, prices, eligibility filter, transfer cost and captain scoring. For seeds 40–44, I used `sample(players, Random(seed), seed % 4 + 1)`. Enumeration evaluated holding plus every legal pair of sale and purchase, using the existing fixed-squad weekly lineup function.

| Seed | Legal swaps | Both methods' projected total | Solver, seconds | Enumeration, seconds |
|---:|---:|---:|---:|---:|
| 40 | 1,956 | 168.047 | 0.754 | 0.044 |
| 41 | 1,339 | 147.667 | 0.926 | 0.031 |
| 42 | 2,037 | 168.568 | 0.693 | 0.046 |
| 43 | 1,911 | 133.342 | 0.809 | 0.043 |
| 44 | 1,213 | 130.751 | 1.949 | 0.028 |

The median was 0.809 seconds for the solver and 0.043 seconds for enumeration. This is a five-case local timing, excluding input preparation. It is not an end-to-end or universal speed claim. Compare objectives and tie-breaking against the solver on randomized legal squads, zero free transfers, blank and double weeks, equal scores and unprofitable moves. Use the fast path only for proven cases. Keep the solver for multi-transfer and joint decisions.

## Research direction

1. **Improve the match between the simulator and a manager's score.** Add bench order, automatic substitutions and vice-captain fallback before comparing to public averages. Freeze identical initial squads and deadlines and report weekly paired differences. The 24 starts share six weeks of outcomes.
2. **Evaluate what changes the decision.** Log the projected margin over holding, the best alternate plan, cash left and sensitivity to a missed start. Evaluate realised net points, regret against the declared baseline and avoidable hits. Validate any uncertainty threshold on later deadlines before showing it as confidence.
3. **Target the most costly forecast errors.** Break down misses by position, doubtful status and expected playing time. Compare the effect of a feature on selection and realised gain as well as prediction error. Keep the current projection and rolling defaults until gains repeat on unseen deadlines.
4. **Keep language models optional.** [The replication](replication.json) gave 236 supported raw answers for teacher training and 237 for rule training over the same 100 cases repeated at three seeds. The displayed comparison changed once per seed. Collect independent preferences on genuinely different, supported statements before paying for further training. Keep GW20–23 untouched for the registered test.

## Recommended delivery order

| Order | Change | Effort | Exit criterion |
|---|---|---|---|
| 1 | Checkpoint the current tree and isolate the frozen evaluation | Small | Clean export passes the full suite and the original lock still verifies with local artifacts |
| 2 | Fix selection state, chip history and interrupted-checkpoint detection | Small | Three reproductions become passing regression tests |
| 3 | Unify squad gain, explanations and single-transfer enumeration | Medium | GW13 reversal is covered and the solver parity suite passes |
| 4 | Separate finalisation, source timing and cache identity | Medium | Late corrections, no-next-event and stale-cache tests pass |
| 5 | Separate planner and research dependencies, then split the UI and reports | Medium | A model-free install runs the core workflow and browser test |
| 6 | Improve substitution modelling and collect prospective results | Larger and time-dependent | Publish paired weekly results with misses and limitations, then revisit forecasting and training |

## Verification scope

I ran `bash scripts/checks.sh`, verified 16 saved snapshot pairs, checked the prospective lock and ran targeted Chromium interactions. I ran the committed tree in a temporary archive and measured the working tree with `coverage run --branch --source=src -m pytest -q` using temporary tooling. The 109 pytest cases covered **56% combined statements and branches**. The optimiser rules, fixed-plan solver and joint solver reached 100% on this measure. The main replay reached 17%, event forecasts 22%, prospective evaluation 27%, and the web server, replication runner and seven-policy runner had no pytest execution. Browser checks and separately run research scripts are outside that number.

The review used saved model and league results. It did not retrain models, run future evaluation, change the live schedule, publish the repository or modify runtime behaviour. All timing and ranking comparisons above are local diagnostics.
