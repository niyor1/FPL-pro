# Review checklist

Working log for the full project review started 20 December 2026 against `main` at `554c7dc` (clean tree). Diagnostics run in an isolated clone under the session scratchpad, never in the working tree.

## Environment

- [x] Windows 11, Python 3.12 venv with `requirements/dev.txt`, Node 24. No MLX, Ollama or adapters on this machine.
- [x] Isolated clone with live GW17 capture (20 Dec 2026 16:32 UTC), pinned archive GW6–16 and final results GW1–15. GW20–23 not touched (not yet played).

## Inspection

- [x] Repository structure, git history, working tree
- [x] All `src/` modules read in full
- [x] Tests, scripts, configs, CI, benchmarks, examples
- [x] Docs and experiment JSON (read after forming independent views)
- [x] Prior reviews compared (`docs/engineering-review.md`, `docs/project-review.md`)

## Checks executed

- [x] `pip check`, ruff lint and format, `node --check`, `bash -n`
- [x] pytest (Windows needs a `resource` stub; 122/123 pass, 1 Windows path-separator failure)
- [x] `python -m src.advisor --benchmark`
- [x] `python -m src.eval.prospective` (fails without adapters; traceback)

## Diagnostics

- [x] D1 forecast accuracy and calibration vs FPL `ep_next` (walk-forward GW7–15) → [03 §2.2](03-data-and-forecasting.md#22-how-good-is-it-d1-walk-forward-gw715-9-gameweeks)
- [x] D2 closed-loop replay: 16 squads × 5 policies × GW7–15, FT banking, hits, paired intervals, power → [04](04-optimisation-review.md#w4-hits-lost-points-longer-horizons-did-not-help-closed-loop)
- [x] D2b open-loop optimality gap (rolling vs joint default vs joint full pool) and horizon/hit inflation → [04](04-optimisation-review.md#w6-the-default-planner-is-slow-and-slightly-suboptimal)
- [ ] D3 decision-level replay with the forecast swapped (projection vs `ep_next`). **Not run.** D2 used the production projection only. Left to EVAL-01, which makes the forecast a policy parameter.
- [x] D4 Monte Carlo event simulation vs analytic expectation: analytic argument from the code (`events.py:125-147`), no script → [03 §2.4](03-data-and-forecasting.md#monte-carlo)
- [x] D5 LLM results re-analysis from committed JSON → [05](05-machine-learning-review.md)
- [x] D6 dashboard screenshots (demo and real) at four viewports → [06](06-dashboard-review.md), [screenshots/](screenshots/)
- [x] D7 data quality: capture age, `ep_next == form`, duplicate names, blanks/doubles → [03 §1.2](03-data-and-forecasting.md#12-findings)
- [x] D8 latency by horizon and limit → [08 §3](08-testing-and-performance.md#3-benchmarks)
- [x] Coverage measured (pytest-cov in the scratch venv only): 58% → [08 §2](08-testing-and-performance.md#2-existing-checks)
- [x] Prototype checks: no console errors and no horizontal overflow at 1440 and 390 px; interactions exercised

## Deliverables

- [x] 01–10 review documents
- [x] README index with a consolidated recommendations table
- [x] `backlog.json` (34 tasks, all required fields, dependencies validated)
- [x] Prototypes: index plus 3 concepts, fictional data, offline
- [x] Internal links verified (script check)
- [x] `git status` shows only `docs/reviews/` as new; no tracked file changed
- [x] Temporary dashboard servers started for the review stopped
