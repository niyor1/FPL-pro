# 02 · Architecture review

[Index](README.md) · Evidence: source read in full at `554c7dc`; static import analysis; test run on Windows (see [08](08-testing-and-performance.md)).

## 1. What the system is today

About 7,200 lines of Python in `src/`, a 1,000-line vanilla JS dashboard and 1,650 lines of tests. Three products share one package:

1. **Planner** (user-facing): ingest a snapshot → heuristic projection → MILP transfer planner → local HTTP dashboard.
2. **Forecast and policy research**: walk-forward replays, event models, virtual leagues, risk simulations.
3. **LLM research**: synthetic scenario generation, teacher labelling, MLX LoRA training, evaluation and audit tooling.

By line count, research code (`eval/`, `generation/`, `train/`, `validation/`, `inference/`, `matching/`, `tracking.py`, research forecasts and `backtesting/` minus `decisions.py`) is about **4,800 lines (67%)** of `src/`. The user-facing path, including the `decisions.py` and `scenarios.py` helpers it borrows, is about 2,100 lines.

```mermaid
flowchart LR
  subgraph Ingest
    API[FPL API] --> RUN[ingest/run.py<br/>capture, normalise]
    GH[GitHub archives] --> RUN
    RUN --> SNAP[(data/processed/*.json)]
    API --> RES[(data/raw/results)]
    CI2[FPL Core Insights] --> SHOTS[ingest/shots.py]
  end
  subgraph Forecast
    SNAP --> MODEL[forecast/model.py<br/>project()]
    SNAP --> ROLL[forecast/rolling.py<br/>build()]
    RES --> ROLL
    SHOTS --> ROLL
    AV[forecast/availability.py] --> MODEL
    AV --> ROLL
  end
  subgraph Optimise
    MODEL --> PLAN[optimiser/plan.py<br/>solve()]
    PLAN --> TL[optimiser/timeline.py<br/>rolling plan]
    MODEL --> JOINT[optimiser/joint.py]
    RULES[optimiser/rules.py] --> PLAN & TL & JOINT
    DEC[backtesting/decisions.py<br/>lineup()] --> TL & JOINT
  end
  subgraph App
    TL --> ADV[advisor.py<br/>advise()]
    PLAN --> ADV
    ROLL --> ADV
    GEN[generation/scenarios.py] --> ADV
    VAL[validation/*] --> ADV
    INF[inference/*] -. optional .-> ADV
    ADV --> WEB[web/run.py] --> UI[web/app.js]
  end
  subgraph Research
    BT[backtesting/*] --> SNAP
    EV[eval/*] --> GEN
    TR[train/run.py] --> MLX[(adapters)]
    EVT[forecast/events.py]
  end
```

## 2. Strengths worth preserving

- **Independent legality layer.** `optimiser/rules.py` validates squads and moves separately from the solver, and every solver output is replayed through `check_move` (`timeline.py:137`, `joint.py:134`). This is the single best engineering decision in the repository.
- **Integer money.** Prices in tenths throughout, validated on entry (`rules.py:16-46`).
- **Immutable, hash-addressed captures** (`ingest/run.py:99-111`) with a verifier that rebuilds processed data from raw (`ingest/verify.py`).
- **Atomic writes** (`core.save`) and deterministic seeds everywhere.
- **Honest documentation.** The validation docs report negative results and small samples. This is rarer than it should be.

## 3. Problems, in order of cost

### 3.1 The product and the research share one undifferentiated package
- The planner imports research modules. `optimiser/timeline.py` and `joint.py` import `lineup` from `backtesting/decisions.py`. `advisor.py` imports `generation/scenarios.py` for the sample squad, and `validation/*` and `inference` for an optional explanation that affects one sentence in one mode.
- `advisor.advise()` (154 lines, `advisor.py:122`) mixes four responsibilities: validation, auto planning, manual shortlist enrichment (profiles, per-option scenarios and forced comparisons) and LLM explanation.
- `timeline()` (181 lines) mixes chip-rule validation, state transitions and policy search.
- **Impact:** every planner change risks the frozen evaluation (`configs/final-lock.json` hashes `generation/scenarios.py`, `forecast/model.py`, `optimiser/rules.py` and others). The lock covers production files, so improving the forecast or rules would break the reserved GW20–23 test. That makes the LLM experiment a brake on the product.

### 3.2 Three implementations of the same state machine
Squad state transitions (bank, selling price, free-transfer roll-over, Free Hit reversion) exist in `timeline.simulate` (`timeline.py:103-170`), `joint.optimise` replay (`joint.py:123-165`) and `league.choose` (`league.py:47-77`). The selling-price formula appears only in `league.sale`. `timeline` and `joint` assume the selling price equals the purchase price for anything bought inside the plan. That holds only while prices are fixed. There is no single `SquadState.apply(action)` function. The prior engineering review flagged this, and it is still open.

### 3.3 Hidden file-system coupling in the forecast
`forecast/rolling.build()` silently reads `data/raw/<season>/results/*.json` and shot overlays through `history_before()` (`rolling.py:12-22`). A forecast is therefore not a pure function of its snapshot. Running the same snapshot on two machines gives different minutes profiles depending on which result files happen to exist. The dashboard's expected-minutes table is affected, and so would any future forecast that used `build()`.

### 3.4 Dicts everywhere, no schema
Snapshots, squads, plans, weeks and options are untyped dicts with implicit keys (`net`, `net_points`, `projected`, `utility` all mean "projected points"). `lineup()` returns `projected`, `league.choose` renames it to `utility`, `plan.solve` returns `net_points` and `timeline` returns `net`. The JS mirrors these ad hoc (`app.js:257`, `app.js:548`). There is no type checking (no mypy or pyright in CI) and no `pyproject.toml`.

### 3.5 Error handling
- `web/run.py:122` catches `ValueError, TypeError, AttributeError, KeyError`. Any other exception (a PuLP or HiGHS failure, `ZeroDivisionError`, a `RuntimeError` from a solver, a `requests` error in `/team` that is not a `RequestException`) drops the connection with no JSON body, and the UI shows a generic fetch error.
- `require(...)` raises `ValueError` for both user errors and internal invariant violations (`"Replayed plan disagrees with optimiser"`). The UI shows both to the user verbatim.
- `prospective.py:91` reads adapter files before deciding whether anything is pending, so the documented readiness command crashes with `FileNotFoundError` on any machine without adapters.

### 3.6 Portability
- `src/tracking.py:3` imports the Unix-only `resource` module. `tests/conftest.py` imports `tracking`, so **pytest cannot even collect on Windows**. The README targets macOS and Linux, but the README's own SSH section assumes a Windows client, and a contributor on Windows hits this immediately.
- `Path.read_text()` is called without `encoding=` (for example `tests/test_release.py:27`), which fails on Windows cp1252 for the UTF-8 docs.
- `ingest/schedule.py` is macOS launchd-only. That is acceptable, but it should be documented as optional.

### 3.7 Configuration
`configs/default.yaml` is loaded at import time into a global (`core.CFG`). Model names, seeds and the API URL are global, and the season is hard-coded in several places (`timeline.py:44` `snapshot["season"] == 2026`, `shots.py:86`, `events.py:246` `raw/2026`, `league.py` defaults). The **chip validation refuses any season other than 2026**. The planner's chip feature will break on 1 August 2027 without a code change.

### 3.8 Dead and vestigial code
- `benchmarks/bench.py`, `benchmarks/run.py` and `benchmarks/prompt.txt`: the original full-prompt experiment, superseded.
- `src/eval/challenge.py`, `scale.py`, `improvements.py` and `reasoning.py`: one-off studies whose conclusions are already recorded.
- `src/matching/run.py`: a fuzzy-matching audit not used by any pipeline.
- `forecast/events.py:simulate`: Monte Carlo that estimates a closed-form expectation (see [03](03-data-and-forecasting.md#monte-carlo)).
- `docs/metrics.json` is loaded into the **user-facing dashboard** as "Local evaluation results" (`web/run.py:150-157`), which leaks research results into the product.

### 3.9 Repository structure verdict
The `src/` flat layout with task-named packages (`eval`, `generation`, `train`) suits a research notebook. It does not suit an application. It is still workable for continued development if the product core is extracted. A rewrite is **not** justified: the core algorithms are small, correct and tested.

## 4. Proposed architecture

```mermaid
flowchart TB
  subgraph core["fplpro.core (pure, typed, no I/O)"]
    DM[domain.py<br/>Player, Fixture, Squad, Action, Plan<br/>frozen dataclasses / pydantic]
    RU[rules.py<br/>legality + SquadState.apply]
    LU[lineup.py<br/>XI, captain, vice, autosub EV]
  end
  subgraph data["fplpro.data"]
    SRC[sources/fpl_api.py, archive.py]
    STORE[store.py<br/>DuckDB/Parquet tables:<br/>snapshots, fixtures, results, prices]
  end
  subgraph forecast["fplpro.forecast"]
    FI[interface: Forecaster.predict(snapshot_bundle) -> PlayerFixtureForecast]
    F0[baseline.py (current heuristic)]
    F1[minutes.py + events.py (team-strength Poisson)]
    CAL[calibrate.py]
  end
  subgraph plan["fplpro.planner"]
    MILP[milp.py: single joint multi-period model<br/>FT value, decay, pruned pool]
    ENUM[enumerate.py: 1-transfer fast path]
    SCN[scenarios.py: chip / price / risk]
  end
  subgraph app["fplpro.app"]
    SVC[service.py: one decision API]
    HTTP[http.py (FastAPI or stdlib)]
    WEB[web/ (ES modules)]
    LLM[assistant/ optional: tool-calling over service]
  end
  subgraph research["research/ (separate package, may import fplpro, never imported by it)"]
    BT[backtest/]
    LLMX[llm_distillation/ (frozen, archived)]
    REP[reports/]
  end
  data --> forecast --> plan --> app
  core --> forecast & plan & app
  research --> core & data & forecast & plan
```

Key changes:

1. **A typed domain core with a single state transition.** `SquadState.apply(action, prices) -> SquadState` owns bank, selling prices (with the half-rise rule), FT roll-over, chips and Free Hit reversion. `timeline`, `joint`, `league` and any future backtester call it. This removes three divergent implementations.
2. **The forecaster as an interface** with an explicit input bundle: snapshot plus prior results as data, not file reads. This makes forecasts reproducible and pluggable, and it lets the backtester evaluate any forecaster with the same harness.
3. **One planner model** (see [04](04-optimisation-review.md)): a single multi-period MILP with FT value, time decay and a pruned candidate pool. Use enumeration for the one-transfer case. This replaces `plan.solve` + `timeline` rolling + `joint` as three overlapping planners.
4. **A one-direction dependency rule:** `research/` may import `fplpro`, and `fplpro` never imports `research/`. Enforce it with an import-linter contract in CI.
5. **Freeze the LLM experiment in place.** Copy the seven locked files and their unlocked imports into `research/llm_distillation/frozen/` so the GW20–23 run is reproducible without constraining the product (see [05](05-machine-learning-review.md)).

## 5. Incremental migration plan (no big bang)

| Step | Change | Safety net | Effort |
|---|---|---|---|
| 0 | Snapshot the frozen evaluation: vendor the 7 locked files, the scorer **and every `src` module it imports** (the lock misses 9 of them; see [05 §8](05-machine-learning-review.md#8-gap-in-the-frozen-protocol-lock)) into `research/llm_distillation/frozen/`, and point `prospective.py` at them. Verify the lock still matches. Do this only after GW20–23 are scored. | `python -m src.eval.prospective` status unchanged on the Mac with adapters | S |
| 1 | Add `pyproject.toml` with `[project.optional-dependencies] planner/research/mlx/dev`. Make `tracking.resource` import lazy. Add `encoding="utf-8"` to reads. | CI matrix adds `windows-latest` for the planner job | S |
| 2 | Move `lineup()` to `optimiser/lineup.py` and `sample()` to `ingest/demo.py` or `app/sample.py`. Re-export from old paths for the frozen code. | Existing tests | XS |
| 3 | Introduce `domain.py` dataclasses at the API boundary only (request/response of `advise`). Add pydantic validation in `web/run.py`. | New contract tests on JSON shape | M |
| 4 | Extract `SquadState.apply` and switch `timeline`, `joint` and `league` to it one at a time. | Property tests: random legal action sequences give identical bank, FT and hits across all three callers | M |
| 5 | Make `rolling.build()` take `results` explicitly and remove `history_before` file reads from the forecast path. | Snapshot-only reproducibility test | S |
| 6 | Replace `plan.solve` + rolling `timeline` with the unified MILP (see 04) behind a feature flag. Run both and diff during one month of captures. | Parity suite plus closed-loop backtest from [04](04-optimisation-review.md) | L |
| 7 | Split `app.js` into ES modules (`state.js`, `api.js`, `render/*.js`) or migrate (see [06](06-dashboard-review.md#framework)). | Playwright flows | M |
| 8 | Move `eval/`, `generation/`, `train/`, `validation/`, `inference/` and `backtesting/` (except the harness) into `research/`. | import-linter contract | M |

## 6. Code-quality scores (evidence-based)

| Aspect | Score | Why |
|---|---:|---|
| Readability | 7 | Short modules, clear names, docstrings state intent. Very terse in places (`s`, `p`, `r`, `x`), and heavy dict plumbing. |
| Modularity | 4 | Research/product coupling, 150–180-line orchestrator functions, three state machines. |
| Testability | 6 | Pure functions are easy to test and the solver has strong tests. Hidden file I/O in the forecast and global config reduce it. |
| Type safety | 3 | No annotations on most functions, no checker and untyped dict contracts. |
| Error handling | 5 | `require()` is consistent. Broad user/internal conflation and the HTTP catch list is incomplete. |
| Reproducibility | 8 | Hashes, seeds, locks and atomic writes. Only weakened by `history_before` reading whatever is on disk. |
