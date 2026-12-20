# Full project review · FPL-Pro

Independent engineering, ML, optimisation and UX review of commit `554c7dc` (20 Dec 2026). The review is read-only: no existing file was modified. All diagnostics ran in an isolated clone.

**Start with [01 · Executive summary](01-executive-summary.md).**

## Documents

| # | Document | Contents |
|---|---|---|
| 01 | [Executive summary](01-executive-summary.md) | Assessment, weaknesses and opportunities, top 10, scorecard (20 areas), portfolio assessment, KEEP/IMPROVE/REPLACE/REMOVE, 10/50/200-hour plans, radical ideas, comparison with earlier reviews |
| 02 | [Architecture](02-architecture-review.md) | Current and proposed architecture (Mermaid), problems, migration plan, code-quality scores |
| 03 | [Data and forecasting](03-data-and-forecasting.md) | Data pipeline findings, forecast accuracy and calibration vs `ep_next`, model roadmap |
| 04 | [Optimisation](04-optimisation-review.md) | Closed-loop replay, optimality gap, FT value, decay, power analysis, unified MILP |
| 05 | [Machine learning](05-machine-learning-review.md) | What the LLM does, verdict on distillation, where an LLM would help, frozen-lock gap |
| 06 | [Dashboard review](06-dashboard-review.md) | UX audit with screenshots, three concepts compared, framework decision, wording |
| 07 | [Wireframes and design system](07-dashboard-wireframes.md) | Desktop and mobile wireframes for concepts A/B/C, interaction design, tokens, type, components |
| 08 | [Testing and performance](08-testing-and-performance.md) | Test and coverage results, latency benchmarks, 16 defects with reproduction and regression tests, how to reproduce |
| 09 | [Comparable projects](09-comparable-projects.md) | 2026/27 rules check, comparable tools and research with sources, feature matrix |
| 10 | [Roadmap](10-implementation-roadmap.md) | Milestones, dependency graph, plans by budget, constraints around the frozen evaluation |
| — | [backlog.json](backlog.json) | 34 tasks with every required field |
| — | [Prototypes](prototypes/index.html) | Interactive concepts A, B, C (fictional data, open the HTML files directly) |
| — | [Screenshots](screenshots/) | Current dashboard (demo and real data) and the prototypes |
| — | [CHECKLIST.md](CHECKLIST.md) | Review working checklist |

## Key measured results

| Question | Answer | Source |
|---|---|---|
| Is the forecast better than FPL's `ep_next`? | Yes on error: MAE −0.17 [−0.23, −0.11], 9/9 weeks. Ranking gain +0.34 pts/pick [−0.15, +0.91], not significant | [03](03-data-and-forecasting.md#22-how-good-is-it-d1-walk-forward-gw715-9-gameweeks) |
| Is it calibrated? | No: slope 0.78; top decile over-predicted by 0.74 pts | [03](03-data-and-forecasting.md#22-how-good-is-it-d1-walk-forward-gw715-9-gameweeks) |
| Does the default planner beat holding? | +16.4 pts over 9 GW [−17.0, +52.0]: not established | [04](04-optimisation-review.md#w4-hits-lost-points-longer-horizons-did-not-help-closed-loop) |
| Does it bank free transfers? | Never: 144/144 decisions transferred | [04](04-optimisation-review.md#w1-the-planner-never-banks-a-free-transfer-no-ft-value) |
| Is the default planner optimal and fast? | −0.27 pts vs optimum on average, 10.8 s; the joint MILP is optimal in 12/12 at 0.76 s | [04](04-optimisation-review.md#w6-the-default-planner-is-slow-and-slightly-suboptimal) |
| How much data to rank policies? | ~310 GW for +1 pt/wk vs hold; ~72 GW for horizon choices | [04](04-optimisation-review.md#power) |
| Does the distilled LLM help? | Tie: 237 vs 236 of 300 across 3 seeds | [05](05-machine-learning-review.md) |
| Do the tests pass? | 122/123 on Windows with workarounds; 58% coverage; web server 0% | [08](08-testing-and-performance.md#2-existing-checks) |

## Consolidated recommendations

Each recommendation appears once. Full fields (description, files, approach, acceptance criteria, tests, compute cost, impact) are in [backlog.json](backlog.json). Priority: P0 = wrong advice or blocks evaluation … P4 = optional. Effort: XS < 2 h, S 2–6 h, M 6–12 h, L 12–30 h, XL > 30 h. Plan: the budget tier in which the task is scheduled ([10 §3](10-implementation-roadmap.md#3-plans-by-budget)).

| ID | Recommendation | Pri | Effort | Hours | Plan | Depends on | Source |
|---|---|---|---|---:|---|---|---|
| EVAL-01 | Closed-loop policy replay harness in the repository | P0 | M | 10 | 50h | — | [04](04-optimisation-review.md#w4-hits-lost-points-longer-horizons-did-not-help-closed-loop) |
| OPT-01 | Value saved free transfers and decay future weeks | P0 | S | 6 | 10h | — | [04](04-optimisation-review.md#w1-the-planner-never-banks-a-free-transfer-no-ft-value) |
| OPT-02 | Make the joint multi-period MILP the default planner | P0 | M | 10 | 50h | OPT-01 | [04](04-optimisation-review.md#w6-the-default-planner-is-slow-and-slightly-suboptimal) |
| DATA-01 | Team import with true selling prices and free transfers | P1 | M | 6 | 50h | — | [08](08-testing-and-performance.md#def-06) |
| EVAL-02 | Multi-season replay data | P1 | L | 16 | 200h | EVAL-01 | [04](04-optimisation-review.md#power) |
| FC-01 | Calibration layer for projections | P1 | S | 6 | 50h | — | [03](03-data-and-forecasting.md) |
| FIX-02 | Prospective evaluation: report status instead of crashing | P1 | XS | 1 | 50h | — | [08](08-testing-and-performance.md#def-05) |
| ML-01 | Finish the reserved GW20-23 evaluation, publish the negative result, remove the LLM from the product | P1 | S | 6 | 50h | FIX-02 | [05](05-machine-learning-review.md) |
| UX-01 | Keep results visible on change; fix 'Edit squad' | P1 | S | 3 | 50h | — | [08](08-testing-and-performance.md#def-10) |
| UX-02 | Honest headline: this week's gain, window total and range | P1 | S | 4 | 10h | — | [06](06-dashboard-review.md) |
| ARCH-01 | Typed domain core with one squad state machine | P2 | L | 16 | 200h | OPT-02, EVAL-01, ML-01 | [02](02-architecture-review.md) |
| ARCH-02 | Separate research code from the product path | P2 | M | 8 | 200h | ML-01 | [02](02-architecture-review.md) |
| DATA-02 | Capture-time assertions and source de-duplication | P2 | S | 3 | 200h | — | [03](03-data-and-forecasting.md) |
| DOC-01 | Portfolio case study | P2 | M | 8 | 200h | EVAL-01, ML-01, FC-01 | [01](01-executive-summary.md#portfolio-assessment) |
| FC-02 | Pure forecast function with explicit history | P2 | S | 4 | 200h | ML-01 | [08](08-testing-and-performance.md#def-15) |
| FC-03 | Team strength model replacing the FDR multiplier | P2 | L | 20 | later | FC-02 | [03](03-data-and-forecasting.md) |
| FC-06 | Distributional forecast for ranges and P(beat hold) | P2 | M | 12 | 200h | FC-01 | [03](03-data-and-forecasting.md#monte-carlo) |
| FIX-01 | Windows portability and Windows CI | P2 | S | 3 | 200h | — | [08](08-testing-and-performance.md#def-01) |
| FIX-03 | Catch-all JSON 500 in the HTTP handler | P2 | XS | 1 | 50h | — | [08](08-testing-and-performance.md#def-14) |
| OPT-03 | Hit policy, locks and bans as planner inputs | P2 | S | 6 | 200h | OPT-02 | [04](04-optimisation-review.md#6-transfer-strategy-recommendations-for-the-product) |
| OPT-04 | Vice-captain, bench order and bench value | P2 | S | 5 | 200h | OPT-02 | [04](04-optimisation-review.md#w7-lower-severity-gaps) |
| OPT-05 | K-best alternative plans | P2 | M | 6 | 200h | OPT-02 | [04](04-optimisation-review.md#4-alternative-algorithms) |
| TEST-01 | HTTP server tests | P2 | S | 4 | 200h | — | [08](08-testing-and-performance.md#5-missing-tests-and-evaluation-limitations) |
| TEST-02 | Playwright smoke and accessibility tests in CI | P2 | M | 6 | 200h | — | [08](08-testing-and-performance.md#5-missing-tests-and-evaluation-limitations) |
| UI-01 | Progressive dashboard (concept C) | P2 | XL | 40 | 200h | UX-02, OPT-02, DATA-01, OPT-05 | [07](07-dashboard-wireframes.md) |
| UX-03 | Remove research metrics and the regex chat box from the product | P2 | S | 3 | 200h | — | [06](06-dashboard-review.md) |
| ARCH-03 | Cache projections and plans; remove the global compute lock | P3 | M | 6 | later | FC-02, OPT-02 | [08](08-testing-and-performance.md#3-benchmarks) |
| FC-04 | Player share and minutes model | P3 | L | 24 | later | FC-03 | [03](03-data-and-forecasting.md) |
| FC-05 | Analytic event expectation | P3 | S | 4 | later | — | [08](08-testing-and-performance.md#def-16) |
| ML-02 | Tool-calling assistant over the planner | P3 | L | 24 | later | OPT-03, OPT-05, UX-03, ARCH-02 | [05](05-machine-learning-review.md) |
| OPT-06 | Chip timing in the joint MILP; season-agnostic chip rules | P3 | L | 16 | later | OPT-02, ARCH-01 | [08](08-testing-and-performance.md#def-13) |
| TEST-03 | Property tests for rules and FT transitions | P3 | S | 4 | later | ARCH-01 | [08](08-testing-and-performance.md#5-missing-tests-and-evaluation-limitations) |
| DATA-03 | DuckDB/Parquet for derived tables | P4 | M | 8 | later | EVAL-02 | [03](03-data-and-forecasting.md) |
| ML-03 | Natural language to solver constraints | P4 | M | 10 | later | OPT-03, ML-02 | [05](05-machine-learning-review.md) |

## Scope and method
- **Read:** all of `src/`, tests, scripts, configs, CI, README, ROADMAP, PROGRESS, CHANGELOG and docs. The earlier reviews were read after independent findings had been formed.
- **Ran:** existing checks, tests and coverage, and 7 diagnostics (D1, D2, D2b, D5–D8) on live and archived public FPL data in an isolated clone. **GW20–23 (reserved evaluation) were not accessed.** No models were trained.
- **Not done:** D3 (decision replay with the forecast swapped), usability testing with real managers, a security penetration test, and macOS/MLX runs (no Apple hardware available).
