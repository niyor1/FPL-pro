# 03 · Data pipeline and forecasting

[Index](README.md) · Diagnostics D1, D7 (scripts and outputs listed in [08](08-testing-and-performance.md#reproduce)). Data: pinned archive GW6–16 captures, live GW17 capture (20 Dec 2026), final results GW1–15, all fetched into an isolated clone.

## 1. Data pipeline

### 1.1 What is good
- Raw `bootstrap-static` and `fixtures` are stored verbatim, with a SHA-256 over both, a capture timestamp and a hard `captured < deadline` check (`ingest/run.py:51`, `run.py:114-121`).
- `ingest/verify.py` rebuilds every processed table from raw and refuses silent changes. That is real provenance.
- Previous-season priors are hash-pinned and reconciled against official totals (`ingest/previous.py`).
- The shot overlay refuses ambiguous joins and data published after the snapshot (`ingest/shots.py:135-138`). That is the right leakage guard.

### 1.2 Findings

| # | Finding | Evidence | Severity |
|---|---|---|---|
| D-1 | **`ep_next` is form.** In 94–96% of rows in every capture, `ep_next == form` (624/667 at GW6, 634/683 at GW17). The project treats `ep_next` as an "official projection" baseline (`results.md` table, `backtesting/run.py:130`). It is effectively a form baseline counted twice. | D7 output | Medium (evaluation validity) |
| D-2 | **Capture timing.** Archive captures are 7.4–18.4 h before the deadline. The GW16 archive and live GW17 captures were 131 h and 138 h early. Late team news (press conferences, flags updated on Friday) is missing. `ingest/run.py live` has no "is this fresh enough?" warning in the UI. The header shows the capture time, but not as a staleness warning. | D7 | Medium |
| D-3 | **Result files are read at forecast time from disk.** `rolling.history_before` reads `data/raw/<season>/results/{g}.json` captured *after* the forecast deadline (all 15 result files in the clone were captured 20 Dec). The values are final scores of past matches, so this is not future leakage, but corrections and late BPS changes can leak in, and the forecast is not a pure function of its inputs. The prior engineering review raised this. It is unchanged. | `rolling.py:12-22` | Low–Medium |
| D-4 | **Season hard-coded to 2026** in chip validation (`timeline.py:44`), shots (`shots.py:86`), event benchmark (`events.py:246`) and planning (`planning.py:69`). | source | High on 1 Aug 2027 |
| D-5 | **No price history.** Each snapshot has `now_cost` only. The selling-price rule (`league.sale`) is used in simulation, but the planner has no price-change model and the "stress" option is a flat +£0.1m. | source | Low now |
| D-6 | **Identity resolution is fine but fragile at season boundaries.** Within-season `id` is stable. Cross-season joins use `code` (`previous.py`), which is correct. 18–19 duplicate `web_name`s per snapshot (two "Gomez", two "Palmer"). The UI shows `#id` to disambiguate, and `questions.py` requires a unique in-squad match, which is correct. | D7 | Low |
| D-7 | **Doubles and blanks are handled in `project()` by summing fixtures**, but no DGW or BGW exists in GW6–24 of the data available, so that logic has never been exercised on real data. Unit tests use synthetic fixtures only. | D7, `tests/` | Medium (untested path) |
| D-8 | **JSON as the analytical store.** 12 snapshots ≈ 5 MB processed and 37 MB raw. It is fine at this scale. A season of 6-hourly captures is ≈ 1,500 files. Cross-snapshot queries (price history, minutes trends, "who changed status since last capture") need loading every file. | `du` | Low now, Medium later |

### 1.3 Storage recommendation

| Option | Fit | Verdict |
|---|---|---|
| JSON files (current) | Raw immutable archive | **Keep for raw**, gzip it |
| SQLite | Transactional app state (saved plans, league ledger already there) | Keep for app state |
| Parquet + DuckDB | Analytical tables: `player_snapshot(season, gw, captured, id, …)`, `fixture`, `result(season, gw, id, minutes, …, xg, xa)`, `price(date, id, cost)` | **Adopt for derived tables.** It needs no server and is one dependency (`duckdb`). Rebuild deterministically from raw. |

### 1.4 Additional data worth adding (ordered by expected forecast value)

1. **Historical seasons of gameweek-level results** (2016/17–2025/26) from the public [vaastav/Fantasy-Premier-League](https://github.com/vaastav/Fantasy-Premier-League) archive (check its licence, and avoid its post-hoc `xP` column as the repo warns). This is the single largest improvement available. The current model fits on 6–9 weeks of one season. A minutes and points model needs at least 3 seasons.
2. **Team strength from match results/xG**: fit a Dixon–Coles or bivariate Poisson team model on past seasons plus the current season. This replaces FPL's integer FDR, which is coarse and partly ownership-driven.
3. **Bookmaker-implied probabilities** (anytime-scorer, clean-sheet and match odds) are the strongest public predictors in FPL modelling. Check the terms of any source, and store only derived probabilities.
4. **Lineup and press-conference news**: only via the FPL `news` field already captured. Increase capture frequency near the deadline (the launchd job already supports 15-minute captures in the final hour).
5. **Set-piece order**: already captured (`penalties_order` etc.) but used only as a count feature. Use it explicitly as a penalty-taker share in the goal model.

## 2. Forecasting review

### 2.1 What the production model is
`forecast/model.py:project()`:

```
minutes_share = min(1, (minutes/90 + 1) / (team_games + 2))
rate          = (total_points + 6) / (minutes/90 + 2)          # points per 90, shrunk
base          = 0.75 · rate · minutes_share + 0.25 · form
weekly[gw]   += base · availability(p, offset) · (1 − 0.12·(FDR − 3))   per fixture
```

It is a shrunk points-per-90 rate with a form blend, an availability multiplier and a linear FDR multiplier. There is no home/away effect, no opponent strength beyond FDR, and no separation of minutes from per-minute output: `rate · minutes_share` is used, so a player who returns from injury to a starting role is undervalued until minutes accumulate.

### 2.2 How good is it? (D1, walk-forward GW7–15, 9 gameweeks)

Population "buyable": status `a` and minutes > 0 before the deadline (3,474 player-weeks).

| Method | MAE | RMSE | Calibration slope | Spearman within position | Realised pts of top-k per position |
|---|---:|---:|---:|---:|---:|
| **Production projection** | **1.766** | **2.698** | **0.78** | **0.515** | **4.26** |
| `ep_next` (= form) | 1.934 | 2.948 | 0.45 | 0.474 | 3.91 |
| Points per game | 2.073 | 2.859 | 0.56 | 0.453 | 3.78 |
| 50/50 blend proj + ep_next | 1.823 | 2.775 | 0.61 | 0.501 | 4.21 |

Week-clustered bootstrap (9 weeks):
- MAE, projection minus ep_next: **−0.169 [−0.233, −0.114]**, better in 9/9 weeks. This is robust.
- Top-k realised, projection minus ep_next: **+0.34 [−0.15, +0.91]** pts per pick, better in 5/9 weeks. Directionally positive, **not significant**.
- Blending with form does not help (−0.04 [−0.32, +0.26]).

Calibration by decile (projection, buyable):

| Decile predicted | 0.29 | 0.50 | 0.78 | 1.15 | 1.56 | 1.98 | 2.42 | 2.89 | 3.49 | **4.77** |
|---|---|---|---|---|---|---|---|---|---|---|
| Realised | 0.36 | 0.92 | 1.23 | 2.03 | 1.99 | 2.60 | 2.83 | 2.97 | 3.77 | **4.03** |

**Interpretation.** The heuristic is a reasonable baseline and beats the form baseline the project compares against. It is **over-confident at the top**: the top decile, which is where transfers and captains come from, is over-predicted by 0.74 pts per week (18%). Low projections are under-predicted. A slope of 0.78 means the planner sees differences between players as about 28% larger than they are. That inflates every transfer gain and makes hits look better than they are, which is consistent with the project's own result (3-week plans projected 127 and realised 110) and with the closed-loop replay in [04](04-optimisation-review.md) where hit-taking lost points.

### 2.3 Component-by-component assessment

| Component | Current approach | Weakness | Priority fix |
|---|---|---|---|
| Expected minutes | `minutes_share` from season totals (production). A separate recent-weighted profile exists in `rolling.py` but feeds only the UI and research. | Production ignores recency and role changes. Research minutes model (Brier 0.083) is not used. | Use `rolling.minutes_profile` (start/sub/60 probabilities) in production. |
| Start probability | Implicit | Not separated from output rate | Explicit P(start), P(sub), E[min \| start] |
| Goals / assists | Hidden inside total points | No xG/xA use in production, which loses signal and over-rewards finishing luck | Rate = shrunk npxG/90 and xA/90 × team-attack × opponent-defence |
| Clean sheets | Hidden inside total points | FDR only | P(CS) = exp(−λ_opp) from the team model |
| Bonus | Hidden | 2026/27 BPS changes not modelled | Position-level bonus regression on underlying events |
| Defensive contributions | Hidden | 2025/26+ points source not modelled explicitly | Per-90 CBIT/CBIRT rate → P(≥ threshold) via Poisson or NB |
| Fixture difficulty | `1 − 0.12·(FDR − 3)` | Coarse integer, symmetric, no home effect | Team-strength model |
| Form | 25% weight on FPL 30-day form | Double-counts recent points, the noisiest signal | Replace with time-weighted per-90 underlying stats |
| Injury recovery | Hand-set half-lives (1 week doubt, 3 weeks injury) and news-date parsing | Not fitted. The project's fitted model was worse, which is honest. | Keep; fit only with multi-season data |
| Captaincy | Highest projected | No variance consideration and no vice-captain fallback | See 04 |

### 2.4 <a id="monte-carlo"></a>Monte Carlo event simulation (`forecast/events.py:125-147`) is unnecessary
`simulate()` draws 1,024 independent Bernoulli outcomes per event and returns the **mean**. With independent draws the mean equals the closed-form expectation, `P(app) + P(60) + gp·P(goal) + 3·P(assist) + 2·P(defcon) + cp·P(CS)`, so the simulation adds only noise (standard error ≈ 0.05–0.1 pts per player) and runtime. Either compute the expectation directly, or keep simulation **only** if you need the distribution (quantiles, P(haul)) and then model correlation (team goals drive both goals and clean sheets). It also caps each player at one goal and one assist, which biases attackers downward. That probably explains part of its weak decision results (+0.69 vs +3.01 for the heuristic).

### 2.5 Approaches evaluated

| Approach | Problem solved | Data required | Available now? | Compute | Failure modes | Worth it? |
|---|---|---|---|---|---|---|
| **Calibration layer** (isotonic or linear on the out-of-fold projection) | Over-confident top end | Current data | **Yes** | Trivial | Small-sample instability; refit weekly with shrinkage | **Yes, P1, quick win** |
| **Team-strength Poisson / Dixon–Coles** | Replace FDR. Gives λ for goals and CS. | Match results + xG, ≥2 seasons | Partly (current season in snapshots; past via archive) | Seconds | Promoted teams, early season | **Yes, P1** |
| **Player share model** (npxG/90, xA/90 share of team λ, shrunk to position prior; AIrsenal-style) | Separates role from luck | Match-level player stats | Yes for this season (`results/*.json` has xG/xA per match) | Seconds | Role changes, small samples | **Yes, P1** |
| **Minutes model** (logistic for start/sub plus a regressor for minutes) | The biggest error source in FPL | Current + previous season usage | Yes. Already prototyped in `events.py`, Brier 0.083 vs 0.088 | Seconds | Rotation, new signings | **Yes, promote the existing one** |
| Negative binomial for DefCon counts | Over-dispersion of CBIT | Match-level defensive stats | Yes (`defensive_contribution` in results) | Trivial | Threshold changes | Yes, inside the event model |
| Bayesian hierarchical (NumPyro/PyMC) | Principled shrinkage + uncertainty | Same as above | Yes | Minutes per refit | Engineering complexity, slow iteration | **Later (P3)**, once the frequentist version exists |
| GBMs (LightGBM/CatBoost/XGBoost) on total points | Non-linear interactions | **Many seasons** of rows | **No**: 6–9 weeks of one season. The project's own boosted trees lost to the heuristic on decisions. | Seconds | Overfit and leakage risk; no structure | **Not now.** Revisit with ≥3 seasons, as a residual model on top of the structural model. |
| Ensembles | Variance reduction | Multiple decent models | No | Low | Hides miscalibration | After the two-model stage |
| Deep learning / LLM forecasting | — | Large data | No | High | — | **No** |
| Monte Carlo of correlated outcomes | Distributions for risk, captaincy and rank | Structural event model | After the team model | Low | Mis-specified correlation | **Yes, P2**, after the event model is calibrated |

### 2.6 Recommended forecasting roadmap, in order of benefit
1. **Calibrate the existing projection** (out-of-fold isotonic, refit each week on all prior weeks). Expected effect: smaller, more realistic transfer gains, fewer marginal transfers and hits. Acceptance: calibration slope within [0.9, 1.1] on later weeks, and the top-decile bias halved.
2. **Swap the minutes term** for the existing `rolling.minutes_profile` / `events.predict` probabilities. Acceptance: minutes MAE and start Brier improve on weeks not used for tuning.
3. **Structural event model v1**: team λ from a Dixon–Coles fit, player npxG/xA shares, CS from the opponent λ, DefCon via NB, bonus via a simple position regression. Closed-form expectation.
4. **Multi-season backfill** (historical archive) so that steps 2–3 can be fitted and validated on ≥3 seasons.
5. **Distributional output** (simulation with shared team-goal draws) for captaincy, risk and rank-aware features.

### 2.7 Evaluation improvements
- **Report on the decision-relevant population:** available players with minutes, by position, with top-k realised points as a primary metric next to MAE. RMSE over all 680 players is dominated by easy zeros.
- **Cluster all uncertainty by gameweek.** Players in the same week share fixtures and outcomes. The independent unit is the gameweek, and there are 9 of them.
- **Use a real external baseline.** `ep_next` is form. Add OpenFPL's published models (MIT licensed; see [09](09-comparable-projects.md)) as a benchmark, or at least a fitted linear model on xG/xA/minutes.
- **Use variance-reduced targets for decision evaluation:** score decisions against *underlying expected points* (points recomputed from the realised match's minutes, xG, xA and team xGA) as well as actual points. Actual-points decision differences need ~77–310 gameweeks for 80% power (see [04](04-optimisation-review.md#power)). xP-based scoring needs far fewer.
- **Pre-register forecast experiments** the way GW20–23 was pre-registered for the LLM.
