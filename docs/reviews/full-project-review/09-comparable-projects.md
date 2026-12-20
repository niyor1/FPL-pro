# 09 · Comparable projects and research

[Index](README.md) · Research done on 20 Dec 2026 with web search and page fetches. A claim marked **(unverified)** came only from secondary pages or search snippets, and the primary source was not read in this review. Where the project's own `docs/related-work.md` already cited a primary source, that is noted.

## 1. Official rules check (2026/27)

| Rule | Source | Implementation | Status |
|---|---|---|---|
| Four chips (WC, FH, TC, BB) once per half; first set must be used by the GW19 deadline and does not carry over | [PL: chips 2026/27](https://www.premierleague.com/en/news/4679879) | `timeline.py:42-94` splits halves at GW19/20 | ✔ |
| Only one chip per gameweek | Same | Only one chip can be specified per plan | ✔ (by construction) |
| No Free Hit in GW1; no FH in GW19 then GW20 | Same | `timeline.py:84-94` blocks *any* consecutive FH and FH in GW1 | ✔ (slightly stricter than the cited text; the general consecutive-FH rule was not confirmed in the fetched text) |
| Free transfers roll to a maximum of five; no AFCON top-up in 2026/27 | [PL: changes 2026/27](https://www.premierleague.com/en/news/4679873/all-you-need-to-know-about-changes-to-fpl-for-202627) | `min(5, max(0, ft − n) + 1)` | ✔ |
| BPS changed to reduce overlap with DefCon and to help GKs, full-backs and attackers; DefCon points stay | Same | Not modelled (bonus is inside total points) | Gap; see [03](03-data-and-forecasting.md) |
| Scores final at 09:00 UK the day after the last match | Same | `ingest/run.py outcomes` requires `data_checked` | ✔ |
| FT behaviour when playing WC/FH; selling-price formula; auto-subs; vice-captain | Official rules page returned no readable text | Code keeps FT on WC/FH and uses half-rise rounded down in simulation | **Not verified in this review**. Recheck against `fantasy.premierleague.com/help/rules` in a browser. |

## 2. Projects and services

| Project | What it is | Forecast method | Optimisation | Evaluation | Licence / access |
|---|---|---|---|---|---|
| **OpenFPL** ([paper](https://arxiv.org/abs/2508.09992), [code](https://github.com/daniegr/OpenFPL)) | Open-source points forecaster | Position-specific ensembles on public FPL API and Understat data | None (forecast only) | **Prospective** 2024/25 test against FPL Review's paid Massive Data model; reports parity overall and an edge for >2-pt returns | MIT (per paper abstract) |
| **AIrsenal** ([repo](https://github.com/alan-turing-institute/AIrsenal)) | End-to-end Bayesian FPL bot | Team scoreline model (bpl-next) + NumPyro player-involvement model; trinomial goal/assist mapping to points | Transfer search over N weeks ahead | Not reviewed | Open source (licence not checked) |
| **Open FPL Solver** / Sertalp B. Cay's tools (cited in `docs/related-work.md`: [solver.py L790-826](https://github.com/solioanalytics/open-fpl-solver/blob/main/dev/solver.py#L790-L826)) | Multi-period MILP solver taking external projections | External (FPL Review, etc.) | Joint multi-period MILP with **FT value, bank value, time decay**, hits, chips | Community use | Open source (licence not checked here) |
| **FPL Review** ([solver settings docs](https://docs.fplreview.com/the-model/solvers/settings/)) | Commercial projections + solver | "Massive Data" model (proprietary) | Solver with **FT Value** (≈1.5–2.0 recommended), **Time Decay** (e.g. 0.85/wk), **Transfer Depth** horizon a couple of GWs short of the projection horizon, Burn FT value | Proprietary; OpenFPL uses it as the benchmark | Paid |
| **Fantasy Football Hub** ([site](https://www.fantasyfootballhub.co.uk/rate-my-team)) | Commercial suite | "Player Points Predictions" (method not public) | "AI Transfers", "AI Team Rating", planners, fixture analyser, player comparison, price changes, live rank (from site navigation) | Not public | Paid (some tools free) |
| **Fantasy Football Scout** ([benefits](https://www.fantasyfootballscout.co.uk/benefits)) | Content + data + projections | Projected points (method not public) | Members' tools **(unverified detail)** | Not public | Paid |
| **FPL.team**, **FPL Optimized** web tools | Planner and team-summary UIs | External | Planner / squad summary | Not reviewed | **(unverified)** |
| **Dastan methodology** (cited in `related-work.md`) | Open evaluation write-up | — | — | Scores within each GW; separates full pool from players with substantial minutes | Open |

## 3. Feature comparison matrix

| Feature | FPL-Pro now | Comparable implementation | Potential improvement | Value | Difficulty |
|---|---|---|---|---|---|
| Points forecast | Heuristic PP90 + form + FDR | OpenFPL ensembles; AIrsenal Bayesian team + player models; FPL Review proprietary | Structural team-strength + player-share model, calibrated | **High** | M–L |
| Minutes model | Season share (production), fitted model only in research | AIrsenal heuristics; commercial manual minutes | Promote the existing fitted minutes model | High | S |
| Prospective evaluation | Pre-registered GW20–23 for the **LLM** only | OpenFPL prospective season vs commercial baseline | Pre-register the **forecast** for the rest of 2026/27 and benchmark against OpenFPL | High (credibility) | S–M |
| Multi-period planner | Rolling greedy re-solve + optional 4-week joint MILP on a small pool | Joint MILP with FT value, decay, bank value, horizon buffer | One joint MILP with FT value + decay + pruned pool | **High** | M |
| Free-transfer value | None (any positive gain spends a FT) | 1.5–2.0 pts per saved FT | Add an `ft_value` parameter, default ~1.5 | High | XS–S |
| Time decay | None (week 8 weighted like week 1) | 0.85–0.9 per week | Add a `decay` parameter | Medium | XS |
| Chip planning | One user-chosen chip and week, evaluated | FPL Review chip-timing solver | Search chip weeks automatically within the joint MILP | Medium | M |
| Vice-captain / autosubs / bench order | None | Standard in commercial planners **(unverified)** | Expected-autosub value; bench order output | Medium | S–M |
| Ownership / EO / rank | None | FFHub live rank; FPL Review EO-based expected gain/loss **(per third-party reproduction)** | EO from public top-10k picks for a rank-aware objective | Medium (for experienced managers) | M–L |
| Player comparison & fixture heatmap | Shortlist table + 2-column fixture chart | Standard in all suites | Fixture heatmap with team-strength λ; compare N players | Medium | S–M |
| Price changes | Flat +£0.1m stress | FPL's own price predictor (2026/27); commercial predictors | Use FPL's new predictor flag if exposed in the API | Low–Medium | S |
| Team import | Public last-GW picks, selling price = market price | Commercial: login import with true selling prices | Compute selling prices from the public transfer history endpoint (purchase price per player) | **High** (removes the biggest manual step) | S |
| LLM assistant | Picks 1 of ≤4 sentences, manual mode only | FFHub "AI" features (method not public) | Tool-calling assistant + NL → constraints | Medium–High (differentiator) | M |
| Local/private | Yes (127.0.0.1, no login) | Mostly cloud SaaS | Keep as a differentiator | — | — |

## 4. Lessons for FPL-Pro

1. **Nobody competitive uses a greedy re-solve without an FT value.** The FPL Review docs make the reason explicit: without FT value the solver is greedy. FPL-Pro's planner spends its FT every week (144/144 decisions in the closed-loop replay, [04](04-optimisation-review.md)). This is the most direct, low-cost lesson.
2. **The credible open forecaster (OpenFPL) is evaluated prospectively against a strong commercial baseline.** FPL-Pro compares against `ep_next`, which is form. Adopt OpenFPL as an external benchmark (MIT), not as a dependency.
3. **AIrsenal's decomposition** (team scoreline model → player share of goal involvements → points) is the right structure for this data volume. Gradient-boosted total-points regressors are not.
4. **Commercial tools differentiate on data** (minutes intel, odds, Opta). An independent project cannot win on data, so it should differentiate on **transparency** (show the λ, minutes and P(start) behind every number), **uncertainty**, **privacy/local** and **conversational planning**.
5. **Do not copy proprietary assets:** no FPL Review projections, no Opta-derived paid feeds, no FFHub UI. Implement ideas (FT value, decay, EO-based gain) independently. They are generic modelling concepts.

## 5. Research references

- Groos, D. *OpenFPL: An open-source forecasting method rivaling state-of-the-art Fantasy Premier League services*, arXiv:2508.09992 (2025). <https://arxiv.org/abs/2508.09992>
- AIrsenal, Alan Turing Institute. <https://github.com/alan-turing-institute/AIrsenal>
- FPL Review solver settings documentation. <https://docs.fplreview.com/the-model/solvers/settings/>
- Dixon, M. & Coles, S. (1997). *Modelling association football scores and inefficiencies in the football betting market*. JRSS C 46(2). Standard team-strength model (not fetched in this review).
- Hsieh, C.-Y. et al. *Distilling Step-by-Step*, arXiv:2305.02301. Already cited in `related-work.md`. It is relevant only as motivation, and FPL-Pro's results did not reproduce a benefit.
- Premier League, *All you need to know about changes to FPL for 2026/27*. <https://www.premierleague.com/en/news/4679873/all-you-need-to-know-about-changes-to-fpl-for-202627>
- Premier League, *What's happening with FPL chips in 2026/27*. <https://www.premierleague.com/en/news/4679879>

**Outstanding research:** the official rules text (FT on WC/FH, selling price, auto-subs), the open-fpl-solver licence and current defaults, FPL.team and FFS feature specifics, and whether FPL's 2026/27 price-change predictor is exposed in the public API.
