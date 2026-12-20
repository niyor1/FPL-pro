# 01 · Executive summary

[Index](README.md) · Review of commit `554c7dc` (20 Dec 2026). The review is independent: conclusions were formed from the code and from measurements before reading the earlier reviews ([§11](#11-comparison-with-earlier-reviews)). Every quantitative claim links to the diagnostic that produced it ([08 §6](08-testing-and-performance.md#reproduce)).

## 1. Overall assessment

FPL-Pro is a **well-engineered research project with a product attached**. Its standout qualities are rare in hobby projects: strict separation of legality from optimisation, a correct MILP core with 100% test coverage, content-hashed snapshots, and a **pre-registered, frozen evaluation** of its LLM work.

The weaknesses are in **what it optimises and what it tells the user**, not in code hygiene:

- The forecast is genuinely better than FPL's own `ep_next`: MAE −0.17 [−0.23, −0.11], better in 9/9 weeks. It is over-confident at the top (slope 0.78).
- The default planner **never banks a free transfer** (144/144 decisions). It inflates multi-week gains with no time decay, and it is the slowest of the project's three planners. The optional joint MILP matched the full-pool optimum in 12/12 cases at roughly 14× the speed.
- The dashboard's hero number ("+51.64 vs hold") is a 4-week, 4-transfer total placed beside a one-transfer decision. Closed-loop replay realised about +1.8 pts/week over holding, with an interval that includes zero.
- Research code is two-thirds of `src` (about 4,800 of 7,200 lines). About 3,000 of those lines (`eval`, `generation`, `train`, `validation`, `inference`) serve an LLM distillation programme whose three-seed replication is a tie (237 vs 236 of 300). In the product, the LLM picks one of 2–4 labels.

**Verdict:** keep the engineering discipline, **re-aim effort from LLM research to decision quality**, and rebuild the dashboard around one honest weekly decision. The next 10 hours should go to free-transfer value, time decay and an honest headline ([M1](10-implementation-roadmap.md#2-milestones)).

## 2. Strengths worth protecting
1. **Legality first.** `rules.check_move` rejects every illegal state. 576 closed-loop replay weeks produced no violation ([04](04-optimisation-review.md#correctness)).
2. **Correct optimisation core.** The MILP formulations are sound, `lineup()` is provably optimal for FPL formations, and `plan`, `joint`, `rules` and `decisions` have 100% line coverage.
3. **Reproducibility.** Content hashes, frozen locks, atomic writes and run ledgers. The release script builds byte-identical archives.
4. **Scientific honesty.** A pre-registered GW20–23 test, paired bootstrap intervals, and published negative or neutral results.
5. **Security hygiene.** Localhost bind, Origin check, CSP, no secrets, no telemetry.

## 3. Five biggest weaknesses
| # | Weakness | Evidence | Fix |
|---|---|---|---|
| 1 | **Planner has no free-transfer value or time decay**: it always spends, and longer horizons manufacture gains and hits | 144/144 decisions at FT=1. Week-1 hits rise from 0/12 (h2) to 4/12 (h6–8) | OPT-01 |
| 2 | **Headline gains are not credible** | "+51.64 vs hold" displayed; realised +16.4 over 9 GW [−17, +52] | UX-02, FC-01 |
| 3 | **Effort concentrated on an LLM component with no measurable benefit** | Replication 237 vs 236 of 300, paired estimates flip sign. About 3,000 of 7,200 `src` lines | ML-01, ARCH-02 |
| 4 | **Evaluation cannot rank policies** | Planner vs hold needs about 310 GW for 80% power at +1 pt/wk; the data covers 9–15 | EVAL-01, EVAL-02 |
| 5 | **Dashboard answers "what did the solver output?" rather than "what should I do?"** | 3,039-option selects, results hidden on any change, inputs below 3,600 px on mobile, regex "chat", research metrics in the product | UX-01, UX-03, UI-01 |

## 4. Five biggest opportunities
| # | Opportunity | Why it is big |
|---|---|---|
| 1 | **Joint MILP with FT value and decay as the only planner** | Better objective, 0.5–1 s instead of 7–34 s, one code path instead of three |
| 2 | **Calibrated, distributional forecast** | Honest ranges and "beats holding in X%". Fixes the inflated gains at their source |
| 3 | **Closed-loop, multi-season evaluation** | Makes every tuning decision measurable; few hobby or commercial tools publish this |
| 4 | **Progressive dashboard (concept C)** | Time to a decision under 30 s on mobile, with B's depth available on demand ([prototype](prototypes/concept-3-progressive.html)) |
| 5 | **Tool-calling assistant on top of a trustworthy planner** | Uses the LLM where it adds value (language), never where it competes with arithmetic ([05](05-machine-learning-review.md)) |

## 5. Ten highest-priority improvements
| Rank | Task | Pri | Effort | Expected effect |
|---:|---|---|---|---|
| 1 | OPT-01 · FT value + time decay | P0 | S | Ends the always-transfer bias; fewer speculative hits |
| 2 | EVAL-01 · Closed-loop replay harness | P0 | M | Every planner change measured in realised points with intervals |
| 3 | OPT-02 · Joint MILP as default | P0 | M | 5–30× faster, never worse in tests |
| 4 | UX-02 · Honest headline (this GW, window, range) | P1 | S | Removes the most misleading number |
| 5 | FC-01 · Walk-forward calibration | P1 | S | Slope 0.78 → ~1.0; deflates inflated gains |
| 6 | DATA-01 · True selling prices and FT import | P1 | M | No unaffordable advice; one-step onboarding |
| 7 | ML-01 · Score GW20–23, publish, remove LLM from the product | P1 | S | Closes the research credibly; simplifies the product |
| 8 | UX-01 · Results stay visible; fix "Edit squad" | P1 | S | Settings become comparable |
| 9 | EVAL-02 · Multi-season replay data | P1 | L | Enough power to tune defaults |
| 10 | UI-01 · Progressive dashboard | P2 | XL | Usable product on mobile |

## 6. Five most valuable dashboard changes
1. **One decision card:** this week's move (or "roll"), gain this GW, window gain with range, and why. Replaces the "+51.64" headline (UX-02).
2. **Plan strip:** per-GW action, gain, FT before → after, captain and vice. Replaces text blocks and hidden captaincy.
3. **Team-ID import and search-to-replace:** replaces 15 selects and 3,039 options (DATA-01, UI-01).
4. **Progressive updates:** old results stay visible (dimmed) while re-solving in about 1 s (UX-01, OPT-02).
5. **Remove what misleads:** research metrics, the regex chat box and colour-only "IN" markers. Add data freshness and a deadline countdown (UX-03).

## 7. Scorecard (out of 10)

Scores reflect evidence gathered in this review. "Insufficient evidence" is used where a defensible score cannot be given.

| # | Area | Score | Basis | 8 would require | 9 would require | 10 would require |
|---:|---|---:|---|---|---|---|
| 1 | Problem framing and product focus | 5 | Strong decision-support core, diluted by the research programme | Product scope = weekly decision; research isolated | Explicit user segments served by concept C | Validated with real users' outcomes |
| 2 | Architecture and modularity | 5 | Clean leaf modules; research/product coupling; three state machines ([02](02-architecture-review.md)) | Research split; one domain core | Typed boundaries, import contracts enforced | Pluggable forecast/planner with versioned contracts |
| 3 | Code quality and readability | 7 | Short modules, consistent `require()`, ruff clean; terse names, dict plumbing | Type hints on public APIs + checker | No function > 60 lines; typed domain | Exemplary, documented invariants |
| 4 | FPL rules correctness | 8 | Quotas, club limit, FT cap 5, chips per half, FH reversion verified vs 2026/27 rules ([09](09-comparable-projects.md)); selling prices on import wrong | True selling prices; season-agnostic chips | Property-tested rules core | Verified against official rules each season automatically |
| 5 | Data ingestion and provenance | 8 | Hashes, capture times, atomic writes, pinned archive | Capture-time assertions in backtests | Strict-replay mode from contemporaneous captures | Multi-source with reconciliation and provenance UI |
| 6 | Data quality controls | 6 | Verification exists; `ep_next == form` 94–96% unnoticed; duplicate names | Redundancy and freshness checks | Automated anomaly report per capture | Monitored drift with alerts |
| 7 | Forecast accuracy | 6 | Beats `ep_next` on MAE 9/9 weeks; top-k gain not significant | Team-strength + shares model beating current on multi-season | Competitive with public models (e.g. OpenFPL) on a shared benchmark | Best-in-class published benchmark |
| 8 | Forecast calibration and uncertainty | 4 | Slope 0.78; top decile +0.74 over; no intervals | Calibrated (slope 0.9–1.1) | Calibrated intervals with 80% coverage ±5% | Full predictive distributions, validated per position |
| 9 | Optimisation formulation | 6 | Correct MILPs; objective lacks FT value, decay, bench, vice | FT value + decay + bench/vice | Chips in model; K-best | Stochastic/risk-aware objective validated on replay |
| 10 | Optimisation performance | 4 | Default 6.8 s (4 GW), 34 s (8 GW) | Joint default p95 < 3 s | < 1 s p95 for 6 GW | Interactive (< 300 ms) incremental re-solve |
| 11 | Multi-week transfer strategy | 4 | Rolling greedy, always transfers; hits lost points in replay | FT banking that wins on replay | Tuned on multi-season data | Demonstrably beats strong public solvers' defaults |
| 12 | Evaluation methodology | 7 | Pre-registration, paired bootstrap, frozen test; open-loop only for the planner | Closed-loop harness in CI | Multi-season, variance-reduced targets | Prospective, published, independently reproduced |
| 13 | Demonstrated real-world benefit | **Insufficient evidence** | +16.4 pts / 9 GW vs hold, CI [−17, +52]; no live outcomes | — | — | — |
| 14 | ML/LLM component value | 2 | Tie with the rule arm; LLM chooses 2–4 labels | LLM removed from product or doing a task rules cannot | Tool-calling assistant with verified numbers | Measured user benefit |
| 15 | Testing and CI | 6 | 122 pass, 58% line coverage, core 100%; web 0%, JS untested, no Windows | UI smoke + HTTP tests + Windows | Property tests, closed-loop invariants | Mutation-tested core, visual regression |
| 16 | Reproducibility and release | 8 | Byte-identical releases, locks, ledgers; lock misses 9 imported modules; Windows path bug | Transitive lock; cross-platform release | One-command rebuild of every published number | Hermetic environment per result |
| 17 | Security and privacy | 7 | Localhost, Origin check, CSP, no telemetry; no pen-test done | Catch-all errors; dependency audit in CI | Threat model documented; fuzzed API | External review |
| 18 | Dashboard UX | 3 | Inputs at bottom on mobile, results vanish, contradictory advice, regex chat | Concept C core flows | Usability-tested with 5 managers | Measured task success > 90% |
| 19 | Visual design and accessibility | 5 | Coherent palette and type; colour-only markers, 8 controls < 32 px, tooltips on touch | WCAG AA audit passes | Dark/light, reduced motion, screen-reader flows tested | Design system documented and enforced |
| 20 | Documentation and portfolio presentation | 6 | Thorough but long and research-heavy; README clear | One-page case study with results | Diagrams + reproducible numbers + demo video | Publication-quality write-up |

## 8. <a id="portfolio-assessment"></a>Portfolio assessment

**As it stands:** strong evidence of engineering rigour (reproducibility, testing, honest evaluation). It is weaker as evidence of product judgement, because about 40% of the code serves a component that does not change outcomes, and the UI shows the most impressive-sounding number rather than the most truthful one. A sharp interviewer will find both.

**Five substantial additions that would make it stand out:**
1. **Closed-loop, multi-season policy evaluation** with power analysis. It shows you know the difference between a forecast metric and a decision metric (EVAL-01/02).
2. **Calibrated distributional forecast** with a reliability diagram, plus team-strength and player-share models (FC-01, FC-06, FC-03).
3. **A published negative result:** "Distilling a 27B teacher into a 4B student did not beat rules: here is the pre-registered test." It shows integrity and experimental design (ML-01).
4. **Joint MILP with FT value, decay and K-best plans**, benchmarked for speed and optimality gap (OPT-01/02/05).
5. **A polished progressive dashboard** with a documented design system, accessibility audit and Playwright tests (UI-01, TEST-02).

**Interview questions this project should be ready for:**
- "How do you know the planner beats doing nothing?" (Answer with closed-loop intervals and power.)
- "Why does a 4-week plan claim +51 points?" (Calibration and decay.)
- "What did the LLM add?" (Pre-registered result, and why it was removed.)
- "Why MILP and not RL?" ([04 §4](04-optimisation-review.md#4-alternative-algorithms).)
- "What would you do with 10 more hours?" (M1.)

## 9. KEEP / IMPROVE / REPLACE / REMOVE

| KEEP | IMPROVE | REPLACE | REMOVE |
|---|---|---|---|
| `rules.check_move` legality layer | Forecast: calibration, team strength, shares | Rolling greedy planner → joint MILP (OPT-02) | LLM from the user path (after ML-01) |
| PuLP + HiGHS | Planner objective: FT value, decay, bench, vice | 15 squad selects → team-ID import + search-to-replace | "Local evaluation results" panel |
| Content-hashed snapshots, atomic writes, release script | Team import: selling prices, FTs | Regex follow-up box → structured chips, later a tool-calling assistant | Monte Carlo in `events.simulate` (use the closed form) |
| Pre-registered evaluation discipline | Error handling (catch-all 500) | FDR multiplier → team-strength model | Hard-coded season 2026 |
| Localhost-only server, CSP, Origin check | Windows portability | Single long form → progressive layout (concept C) | Research modules from `src` (move to `research/`) |
| `lineup()` greedy (provably optimal) | Test coverage of web/JS | `history_before` disk reads → explicit history input | "Transfer limit" control (→ hit policy) |

## 10. Development plans

| Budget | Contents | Outcome |
|---|---|---|
| **10 h** | OPT-01, UX-02 | The planner can say "roll"; the headline tells the truth |
| **50 h** (≈53) | + EVAL-01, OPT-02, FC-01, DATA-01, ML-01, UX-01, FIX-02, FIX-03 | Measured, fast, calibrated planner; LLM programme closed |
| **200 h** (≈193) | + EVAL-02, ARCH-01/02, FC-02, FC-06, OPT-03/04/05, UI-01, TEST-01/02, UX-03, DATA-02, FIX-01, DOC-01 | Product v0.2 with concept-C dashboard and portfolio case study |

Details, dependencies and acceptance criteria: [10](10-implementation-roadmap.md) and [backlog.json](backlog.json).

## 11. Comparison with earlier reviews

The earlier reviews were read **after** the findings above were formed.

| Earlier finding (`docs/engineering-review.md`, `docs/project-review.md`) | Status at `554c7dc` | This review |
|---|---|---|
| Uncommitted and untracked work; preserve a checkpoint | Tree clean, released as 0.1.0 | **Obsolete** (resolved) |
| Frozen lock hashes 7 files; other dependencies outside the hash | Unchanged | **Agree**, quantified: 9 unhashed imported modules ([05 §8](05-machine-learning-review.md#8-gap-in-the-frozen-protocol-lock)) |
| Rank replacements by team gain, not individual forecast (13/400 reversals) | Still present (`advisor.py:189` evaluates only the top 10 by individual score) | **Agree.** Subsumed by the joint MILP and the enumeration path |
| Follow-up answers about the wrong player; chip history lost on import/export | Not fixed (`app.js` carries no `chip_history`) | **Agree.** Folded into UI-01 / UX-03 (structured chips) |
| Rolling features read result files captured later | Unchanged (`rolling.py:12-22`) | **Agree** (DEF-15, FC-02) |
| Decouple outcome collection from the next deadline | Not re-tested | No position |
| Single state transition shared by league/rolling/joint | Unchanged | **Agree** (ARCH-01) |
| Enumeration ≈ 20× faster than the solver for 1-for-1 | Not adopted | **Agree**, and extend: the bigger latency win is replacing rolling with joint (default 6.8 s → < 1 s) |
| "No framework migration is needed" for the frontend | — | **Partly disagree.** Fine for the current UI, but concept C's state (plan, scenarios, drawer, progressive updates) justifies vendored Preact+htm with no build step ([06 §8](06-dashboard-review.md#framework)) |
| Keep LLMs optional; gather independent preferences before more training | Programme continued | **Disagree on direction.** Stop after GW20–23, publish, remove from the product. The prior reviews did not question its product value |
| Selling prices equal current prices in the prompt squad | Still true for imports (`team.py:34`) | **Agree** (DEF-06, DATA-01) |
| `project-review.md` describes empty packages and a missing `CLAUDE.md` | Outdated | **Obsolete** (already labelled historical by the engineering review) |
| Not raised before | — | **New:** no FT value or decay (DEF-04); forecast over-confidence (slope 0.78); power analysis showing one season cannot rank policies; joint MILP better and faster than the default; misleading headline; Windows failures |

## 12. Five radical improvements, critically evaluated

| Idea | Upside | Why it might fail | Verdict |
|---|---|---|---|
| **1. Delete the LLM stack entirely** (after GW20–23) | About −3,000 lines from the product package, no MLX/Ollama dependency, clearer story | Loses the chance of a future assistant; deletes a portfolio talking point | **Do it in the product; archive the code in `research/` with the write-up.** Keeps the story, removes the cost. |
| **2. Rebuild the planner as a stochastic scenario MILP** (sample-average over 100–500 correlated forecast scenarios) | Risk-aware plans, real probabilities, captaincy upside | 10–100× solve time; needs a calibrated distributional forecast first; benefit unproven | **Not yet.** Do FC-06 first and use scenarios to *evaluate* deterministic plans. Revisit if replay shows tail-aware choices win. |
| **3. Replace the in-house forecast with a public model** (e.g. consume OpenFPL or FPL Review projections) | Likely better accuracy immediately; frees effort for planning and UX | Licensing/terms; dependence on an external service; loses ownership | **Offer as an optional input** where terms permit, and benchmark against it. Keep the in-house model as the default and the baseline. |
| **4. Mobile-first PWA with deadline notifications** | Where managers actually decide; push "your captain is doubtful" | Needs hosting or a local tunnel, plus auth and privacy work; conflicts with the localhost-only design | **Defer.** Build concept C responsive first. A PWA shell later adds offline use without hosting. |
| **5. Turn the project into an open benchmark** ("FPL decision benchmark": frozen captures, closed-loop harness, leaderboard of policies) | Unique contribution; strongest portfolio signal; attracts contributors | Data-licensing questions about redistributing FPL captures; maintenance burden | **Promising.** Publish the harness and derived, non-redistributive metrics first. Check FPL terms before sharing raw captures. |

## 13. Risks
- **Frozen-evaluation integrity:** editing an unhashed imported module before GW20–23 are scored could silently change the result ([10 §5](10-implementation-roadmap.md#5-ordering-constraints-and-risks)).
- **Over-tuning on one season:** FT value, decay and horizon tuned on GW7–15 would be noise ([04](04-optimisation-review.md#power)).
- **Rules drift:** 2026/27 rule details (FT handling around WC/FH, selling price, autosubs) could not all be verified from official pages ([09](09-comparable-projects.md)).
- **Scope creep in the UI rewrite:** mitigated by shipping UX-01/02 in the current UI first.

## 14. Recommended next milestone
**M1 · Honest planner (10 h): OPT-01 + UX-02.**
- Exit criteria: a synthetic "0.5-point gain" case returns "roll"; the headline equals this week's gain, with the window total labelled.
- Then M2 (≈43 h): closed-loop harness, joint MILP default, calibration, true selling prices, and the GW20–23 write-up.
