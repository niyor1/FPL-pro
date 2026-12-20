# 10 · Implementation roadmap

[Index](README.md) · Machine-readable version: [backlog.json](backlog.json) (34 tasks, every field the brief requires). Priority: **P0** = wrong advice or blocks evaluation · **P1** = high value, do next · **P2** = important · **P3** = valuable later · **P4** = optional. Effort: **XS** < 2 h · **S** 2–6 h · **M** 6–12 h · **L** 12–30 h · **XL** > 30 h.

## 1. Strategy in one paragraph
Fix **what the planner optimises** before polishing how it looks. The forecast is already better than FPL's own `ep_next`, but the planner spends every free transfer and inflates multi-week gains, and the dashboard headline repeats that inflation. Measure every change with a **closed-loop replay**, finish and close the **LLM programme** with its pre-registered result, then rebuild the **dashboard** around one honest decision. Research code moves out of the product path.

## 2. Milestones

| Milestone | Contents | Exit criteria | Cumulative hours |
|---|---|---|---:|
| **M1 · Honest planner** (recommended next) | OPT-01, UX-02 | Synthetic "small gain → roll" test passes; headline = this week's gain; window total labelled | 10 |
| **M2 · Measured planner** | EVAL-01, OPT-02, FC-01, DATA-01, UX-01, FIX-02, FIX-03, ML-01 | Closed-loop harness in CI; joint MILP default with p95 < 3 s; calibration slope 0.9–1.1; true selling prices; GW20–23 result published | 53 |
| **M3 · Product v0.2** | EVAL-02, ARCH-01, ARCH-02, FC-02, FC-06, OPT-03/04/05, UI-01, TEST-01/02, UX-03, DATA-02, FIX-01, DOC-01 | Multi-season evidence for default settings; progressive dashboard live locally; UI smoke tests in CI; case study published | 193 |
| **Later** | FC-03, FC-04, FC-05, OPT-06, ARCH-03, TEST-03, ML-02, DATA-03, ML-03 | Each must beat the current model or planner on multi-season replay before merging | 309 |

```mermaid
flowchart LR
  OPT01[OPT-01 FT value + decay] --> OPT02[OPT-02 Joint MILP default]
  UX02[UX-02 Honest headline] --> UI01[UI-01 Progressive dashboard]
  EVAL01[EVAL-01 Closed-loop harness] --> EVAL02[EVAL-02 Multi-season data]
  EVAL01 --> ARCH01[ARCH-01 Domain core]
  OPT02 --> ARCH01
  OPT02 --> OPT03[OPT-03 Locks / bans / hit policy]
  OPT02 --> OPT05[OPT-05 K-best plans]
  OPT02 --> OPT04[OPT-04 Vice / bench]
  OPT05 --> UI01
  OPT02 --> UI01
  DATA01[DATA-01 Selling prices + FT import] --> UI01
  FIX02[FIX-02 Prospective status] --> ML01[ML-01 GW20–23 result + archive]
  ML01 --> ARCH02[ARCH-02 Split research]
  FC01[FC-01 Calibration] --> FC06[FC-06 Distributional forecast]
  FC02[FC-02 Pure forecast] --> FC03[FC-03 Team strength]
  FC03 --> FC04[FC-04 Player shares]
  ARCH01 --> OPT06[OPT-06 Chip timing]
  OPT03 --> ML02[ML-02 Tool-calling assistant]
  ARCH02 --> ML02
```

## 3. Plans by budget

### 10 hours: stop giving the wrong signal
| Task | Pri | Effort | Hours |
|---|---|---|---:|
| OPT-01 · FT value (1.5) + decay (0.9) in `plan.solve` and `joint.optimise` | P0 | S | 6 |
| UX-02 · Headline = this week's gain; window total secondary | P1 | S | 4 |

**Why this pair:** together they fix the measured always-transfer behaviour (144/144) and the most misleading number on screen, without any architecture change.

### 50 hours: make it measurable and fast (adds 43 h)
| Task | Pri | Effort | Hours |
|---|---|---|---:|
| EVAL-01 · Closed-loop harness (port of review D2) | P0 | M | 10 |
| OPT-02 · Joint MILP as default; incumbent on timeout | P0 | M | 10 |
| FC-01 · Walk-forward calibration | P1 | S | 6 |
| DATA-01 · True selling prices and FT inference on import | P1 | M | 6 |
| ML-01 · Score GW20–23, write the negative result, remove LLM from the product | P1 | S | 6 |
| UX-01 · Results stay visible; fix "Edit squad" | P1 | S | 3 |
| FIX-02 · Prospective eval status instead of a traceback | P1 | XS | 1 |
| FIX-03 · JSON 500 catch-all | P2 | XS | 1 |

### 200 hours: product v0.2 and a portfolio-grade story (adds 140 h)
| Task | Pri | Effort | Hours |
|---|---|---|---:|
| UI-01 · Progressive dashboard (concept C, Preact+htm vendored) | P2 | XL | 40 |
| EVAL-02 · Multi-season replay data | P1 | L | 16 |
| ARCH-01 · Typed domain core (`SquadState.apply`) | P2 | L | 16 |
| FC-06 · Distributional forecast (ranges, P(beat hold)) | P2 | M | 12 |
| ARCH-02 · Split research from product | P2 | M | 8 |
| DOC-01 · Portfolio case study | P2 | M | 8 |
| OPT-03 · Locks, bans, hit policy | P2 | S | 6 |
| OPT-05 · K-best alternatives | P2 | M | 6 |
| TEST-02 · Playwright + axe in CI | P2 | M | 6 |
| OPT-04 · Vice, bench order, bench value | P2 | S | 5 |
| FC-02 · Pure forecast function | P2 | S | 4 |
| TEST-01 · HTTP server tests | P2 | S | 4 |
| FIX-01 · Windows portability + CI | P2 | S | 3 |
| UX-03 · Remove research metrics and the regex chat box | P2 | S | 3 |
| DATA-02 · Capture-time assertions, de-duplicate `ep_next` | P2 | S | 3 |

FC-03 (team strength, P2, 20 h) sits just outside the 200-hour line on purpose. It should start only when EVAL-02 can show whether it helps.

## 4. Quick wins (≤ 4 h each, high value)
UX-02, UX-01, FIX-02, FIX-03, FIX-01, UX-03, DATA-02. All seven together take about 18 hours.

## 5. Ordering constraints and risks

| Constraint / risk | Handling |
|---|---|
| **Frozen evaluation.** GW20–23 must be scored with the locked code. `configs/final-lock.json` hashes `forecast/model.py`, `forecast/availability.py`, `optimiser/rules.py`, `validation/tradeoff.py`, `generation/{scenarios,tradeoff}.py` and `inference/models.py`. | Until ML-01 has scored: FC-01 ships as a separate post-processing module (`forecast/calibrate.py`), and FC-02 and ARCH-01 wait (they depend on ML-01 in the backlog). OPT-01/02 change only `plan.py`, `timeline.py` and `joint.py`, which are not locked. FIX-02's `prospective.py` is not locked. **The lock does not cover modules the scoring path imports** (`core.py`, `ingest/run.py`, `ingest/verify.py`, `eval/{tradeoff,offline,reserve}.py`, `generation/run.py`, `validation/{claims,explanation}.py`; see [05 §8](05-machine-learning-review.md#8-gap-in-the-frozen-protocol-lock)), so leave those untouched too until scoring. |
| Tuning FT value, decay and horizon on one season would overfit (power analysis: [04](04-optimisation-review.md#power)) | Ship defaults from solver practice (1.5, 0.9) in M1. Re-tune only after EVAL-02, on held-out seasons. |
| Joint MILP at 6 GW is unmeasured | OPT-02 acceptance includes p95 < 3 s. Fall back to 4 GW if it misses. |
| UI rewrite stalls | UI-01 depends only on API changes that are useful on their own. The current UI keeps working throughout. |
| New dependencies | Production: none needed until UI-01 (vendored Preact+htm, ~15 KB, no build). Dev-only: Playwright, hypothesis. |

## 6. Resource requirements
- **People:** one developer. All estimates assume familiarity with the codebase.
- **Compute:** a laptop. Closed-loop replays take about 25 min per season on 4 cores. No GPU is required after ML-01 (the LLM work ends).
- **Data:** public FPL API captures (already automated), plus public historical per-gameweek archives for EVAL-02 (tens of MB).
- **Tools:** Playwright and axe-core (dev), hypothesis (dev), and optionally DuckDB (P4).

## 7. Definition of done (every task)
1. Acceptance criteria in `backlog.json` met, with the required tests added.
2. `scripts/checks.sh` green on Linux and macOS (and on Windows after FIX-01).
3. Any change to planner or forecast behaviour is reported through EVAL-01 as paired differences with intervals, not only point estimates.
4. User-facing copy follows the wording rules in [06](06-dashboard-review.md).
