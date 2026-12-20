# 04 · Transfer optimiser review

[Index](README.md) · Diagnostics: D2 closed-loop replay (16 squads × 5 policies × GW7–15), D2b optimality gap and horizon test (12 squads, GW16 capture), D8 latency (GW17 capture). Scripts in [08](08-testing-and-performance.md#reproduce).

## 1. What exists

| Component | Model | Used by default? |
|---|---|---|
| `optimiser/plan.solve` | Single-period MILP. **One** set of transfers now, then a fixed squad with a per-week XI and captain over the horizon. Full player pool (~480 available). Hits = 4·max(0, moves − FT). | Yes (inside the rolling planner) |
| `optimiser/timeline.timeline` | **Rolling greedy.** At each week, call `solve` on the remaining window, execute, roll state forward. Compares "act now" with "wait one week". | **Yes: the dashboard default** |
| `optimiser/joint.optimise` | True multi-period MILP (≤4 weeks) with FT state enumeration, discounted lots, chips, price stress. **Pruned pool** (~50 players). | Optional checkbox |
| `backtesting/decisions.lineup` | Greedy XI (fill positional minima, then best remaining). Captain = best XI player. | Everywhere |

### Correctness
- **No illegal recommendations were found.** In the closed-loop replay, every executed week (16 squads × 4 transfer policies × 9 GW = 576) went through `rules.check_move`, which raises on any violation of squad quotas, ≤3 per club, budget with selling prices, or availability. The run completed without a violation.
- `lineup()` greedy is **optimal** for FPL's formation constraints. These are per-position bounds only, so filling minima with the best per position and then the best remaining is exact.
- The FT update `min(5, max(0, ft − n) + 1)`, the 5-FT cap, chip halves and the Free Hit squad reversion match the 2026/27 rules verified in [09](09-comparable-projects.md#1-official-rules-check-202627).
- The joint model's discounted-lot accounting under price stress is intricate (`joint.py:85-90`) but is protected by an end-to-end replay check (`joint.py:166-170`).

## 2. Reproducible weaknesses

### W1. The planner never banks a free transfer (no FT value)
`solve()` maximises projected points − 4·hits − 1e-5·moves. A saved FT is worth nothing in that objective, so **any** projected gain > 0.00001 spends it. The "wait one week" comparison in `timeline` is not an FT valuation: it compares acting now with skipping a whole week of the new player, so "now" almost always wins.

- **Evidence (D2):** in the closed loop, the default policy made a transfer in **144/144** weekly decisions and **always had exactly 1 FT available**. It never accumulated a second. The median projected advantage of acting now over waiting was 6.0 pts (all ≥1), so even a 1.5-pt "wait threshold" on that comparison changed only 1 decision.
- **Why it matters:** experienced managers and every serious solver (FPL Review recommends FT Value ≈1.5–2.0) bank transfers to fix injuries, doubles and chip weeks without hits. A planner that always spends is structurally a beginner's policy.

### W2. Horizon inflation of gains and hits (no time decay)
Future weeks reuse today's per-fixture projections at full weight. Longer horizons therefore manufacture more "certain" gain and justify more hits.

| Horizon (limit 2, GW16, 12 squads) | 1 | 2 | 4 | 6 | 8 |
|---|---:|---:|---:|---:|---:|
| Projected gain vs hold, per week | 2.94 | 2.94 | 3.71 | 4.28 | 4.43 |
| Squads taking a −4 in week 1 | 0 | 0 | 3 | 4 | 4 |
| Hit points across the plan | 0 | 0 | 12 | 20 | 36 |

The projection itself is over-dispersed (calibration slope 0.78, [03](03-data-and-forecasting.md)), which compounds this.

### W3. Projected gains are not credible as displayed
Per-decision 4-week projected gain averaged **17.5 pts** in the closed loop. The realised advantage of the same policy over holding was **+1.8 pts/week** (+16.4 over 9 weeks). The dashboard headline "+51.64 net points vs hold" (real GW17 sample) is this kind of number. See [06](06-dashboard-review.md).

### W4. Hits lost points; longer horizons did not help (closed loop)
Closed-loop replay: each week a policy re-plans from that week's real pre-deadline capture, executes week 1 only, selling prices follow the half-rise rule, and scoring uses real points (XI + captain − hits, no autosubs). 16 plausible manager squads were built by the solver with noisy projections, GW7–15.

| Policy | 9-week points (mean) | Transfers / squad | Hit pts / squad |
|---|---:|---:|---:|
| Hold (re-pick XI/captain only) | 399.6 | 0 | 0 |
| Rolling, 1 GW, ≤1/wk | **424.8** | 9.0 | 0 |
| **Rolling, 4 GW, ≤1/wk (dashboard default)** | 415.9 | 9.0 | 0 |
| Rolling, 4 GW, ≤1/wk + 1.5-pt wait rule | 415.3 | 8.9 | 0 |
| Rolling, 4 GW, ≤2/wk | 409.0 | 12.9 | 16.5 |

Paired differences with 95% intervals from a bootstrap over the 9 gameweeks (the independent unit):

| Comparison | Δ points / 9 GW | 95% CI | Squads ahead |
|---|---:|---|---:|
| Default − hold | +16.4 | [−17.0, +52.0] | 10/16 |
| 1-GW − hold | +25.2 | [−8.2, +66.3] | 13/16 |
| Default (4-GW) − 1-GW | −8.8 | [−26.4, +6.7] | 7/16 |
| ≤2/wk − ≤1/wk | −6.9 | [−15.6, +0.8] | 7/16 |

None of these differences is statistically established. The directions agree with W1–W3: allowing hits cost points, and a 4-week view did not beat a 1-week view. **Do not read this as "a 1-week horizon is better".** Read it as "the multi-week machinery has not earned its complexity yet, and the evaluation cannot tell".

### <a id="power"></a>W5. One season of replay cannot rank policies
The standard deviation of the per-gameweek mean difference was 6.3 pts (default vs hold), 3.0 (4-GW vs 1-GW) and 1.5 (≤2 vs ≤1). For 80% power to detect a true effect:

| Contrast | +1 pt/week | +2 pts/week |
|---|---:|---:|
| Planner vs hold | ~310 GW | ~77 GW |
| 4-GW vs 1-GW planner | ~72 GW | ~18 GW |
| ≤2 vs ≤1 per week | ~16 GW | ~4 GW |

A season has 38 gameweeks. The existing validation claims (24 seeds × 6 weeks) have far less power than their seed count suggests, because seeds share the same 6 gameweeks. Use **multi-season** replays and **variance-reduced targets** (score against underlying xP from realised minutes/xG/xA, not only against actual points) to evaluate planner changes.

### W6. The default planner is slow and slightly suboptimal
| Planner (GW16, 3 GW) | Projected total vs full-pool optimum | Median time |
|---|---|---:|
| Rolling (default), ≤1/wk | −0.27 pts on average (worse in 9/12, max −0.87) | **10.8 s** |
| Joint, default pool (~49 players) | **= full-pool optimum in 12/12** | **0.76 s** |
| Joint, full pool (486 players) | optimum | 15.3 s |

User-facing latency (D8, GW17, uncontended): auto mode 4 GW ≤1 = **6.8 s**, 8 GW ≤1 = **34.3 s**, 8 GW ≤2 = 17.4 s, manual 4 GW = 2.4 s. The cost comes from `solve()` building per-week XI and captain binaries for every one of ~480 players, re-solved up to 2 × horizon times by the rolling loop, with no warm start.

**On its own, the joint MILP is better and ~14× faster than the default rolling planner.** Its pool heuristic (owned + 3 cheapest + 8 best aggregate + 3 best per week per position) lost nothing in these tests. The dashboard's "joint" checkbox does not use this speed: `timeline()` (`timeline.py:180-191`) runs the rolling plan **and** the joint plan and keeps the better one, so ticking it makes the request slower (h2 ≈ 2.0 s, h4 ≈ 7.5 s in D8), not faster.

### W7. Lower-severity gaps
| Gap | Effect | Fix |
|---|---|---|
| No vice-captain; no autosub value; bench order not output | Under-values bench depth; users must set vice and order themselves | Expected-autosub term: Σ P(starter blanks)·E[bench pts] in the objective, or post-hoc ordering by xP; vice = second-best XI |
| Chip week chosen by the user; one chip per plan | No chip timing advice | Chip binaries per week in the joint MILP (≤1 chip per GW, per-half availability) |
| "Transfer limit" per week (1–5) | Conflates FT budget with hit appetite | Replace with `max_hits_per_week` and `ft_value` |
| Price stress = flat +£0.1m | Weak model of price dynamics | Fine to keep as a scenario; do not invest |
| Chip rules hard-coded to season 2026 (`timeline.py:44`) | Breaks next season | Season-agnostic halves from events |
| Joint limited to ≤4 weeks with a 12-s limit that raises an error | Feature disappears for 5–8 GW | Remove the cap once the pool is pruned; return the incumbent with the gap |
| `hits` in `plan.solve` uses initial FT only | Correct for a single period | Superseded by the unified model |

## 3. Is it maximising the right objective?

| Objective | Appropriate for | Current support | Recommendation |
|---|---|---|---|
| Max expected XI + captain points after hits | Most managers, most weeks | ✔ | Keep as the core |
| + **FT value** (flexibility) | Everyone | ✘ | **Add (P1)** |
| + **time decay** (forecast uncertainty grows) | Everyone | ✘ | **Add (P1)** |
| + bench / autosub value | Everyone | ✘ | Add (P2) |
| + terminal squad value (end-of-horizon xP of the squad beyond the horizon) | Avoids myopic dead-ends | ✘ | Add (P2): small weight on week H+1..H+3 |
| Max expected rank gain (EO-weighted) | Experienced managers chasing rank | ✘ | P3/P4: needs EO data |
| Risk-adjusted (mean − λ·sd, or CVaR) | Risk-averse / protecting rank | ✘ | P3, after the distributional forecast |
| Total squad value | Rarely worth it after GW10 | ✘ | Skip, or a tiny bank-value term |

## 4. Alternative algorithms

| Approach | Fit for FPL | vs current | Verdict |
|---|---|---|---|
| **Direct enumeration** (1 transfer) | 15 × ~40 candidates per position = ~2k swaps, each a greedy XI eval | ~0.04 s vs 0.8 s (prior review's timing), exact | **Use for the "replace one player" mode and 1-FT quick answers** |
| Dynamic programming over FT states | Exact in the FT dimension, but the squad space is huge | Needs per-week candidate moves | Not needed; the MILP already tracks FT states |
| **Rolling horizon (receding) with a joint MILP inside** | Industry standard: solve H weeks jointly, execute week 1, re-solve next week | Current rolling is *greedy within* the horizon, not joint | **Adopt: joint MILP + FT value + decay as the inner model** |
| Joint multi-period MILP (current `joint.py`) | Good with a pruned pool | Better and faster than rolling (W6) | **Make it the default after adding FT value and decay** |
| Beam search over transfer sequences | Useful for scenario lists ("top 5 plans") | Heuristic | Use the MILP with no-good cuts to get the K best distinct plans |
| Constraint programming (OR-Tools CP-SAT) | Strong on combinatorics; integer objective needs scaling | Comparable | Not worth migrating; HiGHS is adequate |
| Stochastic / scenario MILP (sample-average approximation over S forecast scenarios) | Captures injury and haul uncertainty and risk preferences | Needs the distributional forecast (03) | **P3**, after calibration |
| Monte Carlo policy evaluation | Evaluates plans under uncertainty | — | P2 for "probability this beats holding" |
| Reinforcement learning | Huge state space, ~38 decisions per season, few seasons of data | — | **Reject.** MILP + rolling horizon is the right tool. |

## 5. Proposed unified model (replaces `plan.solve` + rolling `timeline` + `joint`)

For weeks t = 1..H with decay γ ∈ [0.8, 0.95], candidate pool P (pruned), binary own/buy/sell/start/captain/vice/chip variables, and integer FT state f_t ∈ {0..5}:

```
max  Σ_t γ^(t−1) [ Σ_i xP_{i,t}(start_{i,t} + cap_{i,t} + tc_t·cap_{i,t}) + β Σ_i xP_{i,t}·bench_{i,t} + bb_t·Σ_i xP_{i,t}·bench_{i,t} − 4·hits_t ]
     + v_FT · f_{H+1} + v_bank · bank_{H+1} + ρ · Σ_i xP_{i,H+1..H+3}·own_{i,H}
s.t. squad quotas, ≤3 per club, budget with lot-specific selling prices,
     f_{t+1} = min(5, f_t − n_t + 1)  (exact via the existing state enumeration in joint.py),
     hits_t ≥ n_t − f_t,  n_t ≤ max_moves_t,  chip ≤ 1 per week, per-half availability, FH reversion,
     user locks/bans, optional max_hits.
```

Defaults: γ = 0.9, v_FT ≈ 1.5, β ≈ 0.1 (approximate autosub value), ρ ≈ 0.3, H = 6, with the pool pruned to the owned players plus the top ~10–15 per position by decayed xP and ~3 cheapest. The default-pool joint MILP took 0.5–1 s at H = 3 on this data. H = 6 with FT-state enumeration has **not been measured**. Benchmark it first (acceptance: p95 < 3 s on the GW17 capture), and fall back to H = 4 if it misses.

Tune γ, v_FT and β with the **closed-loop harness** on multi-season data and xP-based scoring. Do not tune on 2026/27 GW7–15 alone (W5).

## 6. Transfer strategy recommendations for the product
1. Default to **"roll unless the move is worth more than a saved transfer"**, and show that comparison explicitly.
2. Show **this week's** gain prominently and the window total secondarily, both with a range.
3. Show **K = 3 alternative plans** (recommended / roll / aggressive) from the same MILP with no-good cuts.
4. Offer **locks, bans and a hit policy** as first-class inputs.
5. Treat hits as exceptional. Require an explicit preference and show the "break-even" xP.
