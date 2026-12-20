# 08 · Testing, performance and defects

[Index](README.md) · All runs used an **isolated clone** of commit `554c7dc` in a temporary directory. Nothing in the repository was modified. Reproduction: [§6](#reproduce).

## 1. Environment

| Item | Value |
|---|---|
| OS / CPU | Windows 11 Home (26300), laptop CPU, single user |
| Python | 3.12 venv built from `requirements/dev.txt` (`pip check` clean) |
| Data | Live capture GW17 (20 Dec 2026 16:32 UTC, 683 players); pinned archive captures GW6–16; final results GW1–15. **GW20–23 not accessed.** |
| Windows workarounds (outside the repo) | `resource` stub on `PYTHONPATH` ([DEF-01](#def-01)); `PYTHONUTF8=1` ([DEF-03](#def-03)) |

## 2. Existing checks

| Check | Result |
|---|---|
| `pytest` (stock) | **Collection error on Windows**: `ModuleNotFoundError: resource` ([DEF-01](#def-01)) |
| `pytest` with the workarounds | **122 passed, 1 failed** in 13.8 s. The failure is `test_local_documentation_links_ship`, caused by [DEF-02](#def-02). |
| Line coverage (`pytest-cov`, scratch venv only) | **58% overall** (3,776 statements). Optimiser `plan`, `joint`, `rules`, `decisions`, `forecast/model`, `poisson`, `team`, `questions`: 100%. `advisor` 66%, `timeline` 84%, `forecast/events` 28%, **`web/run.py` 0%**, `backtesting/run` 21%, `eval/replicate` 0%, `backtesting/extended` 0%. |
| `ruff check`, `ruff format --check` | Pass (83 files) |
| `node --check src/web/app.js` | Pass |
| `bash -n` on all scripts | Pass |
| `python -m src.advisor --benchmark` | Pass (recommends the documented buy, £3.8m left) |
| `python -m src.eval.prospective` | **Traceback** without adapters ([DEF-05](#def-05)) |

**Assessment.** The tests are good where they exist. The optimiser and legality core are fully covered, and the release and freeze checks are unusually rigorous for a personal project. The gaps are in the places users touch: the HTTP server (0%), the dashboard JS (no tests at all) and the advisor's error paths. The test suite was never run on Windows, although the README does not exclude it.

## 3. Benchmarks

### Latency (D8: GW17 capture, 3 realistic squads, uncontended, median)

| Operation | Time |
|---|---:|
| `project()` 4 GW | 0.004 s |
| Rolling-history build | 0.055 s |
| Auto plan, 1 GW, ≤1/wk | 0.46 s |
| **Auto plan, 4 GW, ≤1/wk (dashboard default)** | **6.8 s** |
| Auto plan, 4 GW, ≤2/wk | 3.3 s |
| **Auto plan, 8 GW, ≤1/wk** | **34.3 s** |
| Auto plan, 8 GW, ≤2/wk | 17.4 s |
| Manual "replace one player", 1 / 4 GW | 0.79 / 2.4 s |
| Timeline with "joint" ticked, 2 / 4 GW | 2.0 / 7.5 s |
| Joint MILP alone, default pool, 3 GW (D2b) | **0.76 s** |
| Rolling planner, 3 GW (D2b, same squads) | 10.8 s |

The counter-intuitive pattern (≤1 transfer per week is *slower* than ≤2) comes from the rolling loop's "now vs wait" re-solves, which multiply with horizon. A server lock serialises requests (`web/run.py:92,111`), so a second browser tab waits for the first solve to finish.

### Dashboard (D6: Playwright, Edge headless)
| Metric | Demo data | Real GW17 data |
|---|---:|---:|
| First plan visible after load | 1.8 s | ~7 s uncontended (measured 20–28 s while D2 was running, discarded) |
| `<option>` elements in the squad editor | 187 | **3,039** |
| Horizontal overflow at 390 / 820 / 1366 / 1920 px | none | none |
| Interactive controls < 32 px tall | 8 | 8 |
| Mobile page height (390 px) | — | 4,124 px; the squad editor and Plan button are at the bottom |

### Memory and compute
Planning memory was not profiled separately: the process stayed small enough not to matter on a laptop. LoRA training recorded 94–102 s at ~3.4 GiB per run (committed run ledger). No discrete GPU is needed.

## 4. Defects

Severity: **High** = wrong advice or a broken primary flow. **Medium** = misleading output, a broken secondary flow or a platform failure. **Low** = polish or robustness.

### <a id="def-01"></a>DEF-01 · Medium · Tests and CLI cannot run on Windows
- **Where:** `src/tracking.py:3` `import resource` (Unix-only). This is reached from `tests/conftest.py` and any tracked CLI.
- **Reproduce:** on Windows, `python -m pytest`.
- **Expected:** tests run, or a clear "unsupported platform" message. **Actual:** `ModuleNotFoundError: No module named 'resource'` at collection.
- **Fix:** import inside a `try`. On Windows report peak memory as `None` (or use `psutil` if it is already present). Add Windows to the CI matrix, or document it as unsupported.
- **Regression test:** monkeypatch `sys.modules["resource"] = None`, import `src.tracking`, and assert the ledger is written with `peak_mb is None`.

### <a id="def-02"></a>DEF-02 · Low · Release archive silently drops allow-listed dot-files on Windows
- **Where:** `scripts/release.py:37` `str(name) not in FILES` (backslash path vs forward-slash allow-list).
- **Reproduce:** on Windows, `pytest tests/test_release.py::test_local_documentation_links_ship` fails with `.github/workflows/checks.yml` missing from `sources()`.
- **Expected:** the same file set on all platforms. **Actual:** `.github/*` is excluded on Windows.
- **Fix:** `name.as_posix() not in FILES`.
- **Regression test:** the existing test already catches this once Windows is in CI. Add a unit test that builds `sources()` with `PureWindowsPath` names.

### <a id="def-03"></a>DEF-03 · Low · Tests read UTF-8 docs with the platform encoding
- **Where:** `tests/test_release.py:27,34` (`read_text()` without `encoding`).
- **Reproduce:** Windows with code page cp1252 → `UnicodeDecodeError`.
- **Fix:** `read_text(encoding="utf-8")` throughout, and set `PYTHONUTF8=1` in CI. **Regression:** the Windows CI job.

### <a id="def-04"></a>DEF-04 · High · Planner never values a saved free transfer
- **Where:** `src/optimiser/plan.py` objective (`value − 4·hits − 1e-5·moves`), `src/optimiser/timeline.py` "now vs wait".
- **Reproduce:** D2 closed-loop replay, policy h4_l1, 16 squads × GW7–15.
- **Expected:** the planner sometimes rolls a transfer when the best move gains less than the value of flexibility. **Actual:** it transferred in **144/144** decisions and FT never exceeded 1.
- **Fix:** add `v_FT · FT_{t+1}` and time decay ([04 §5](04-optimisation-review.md#5-proposed-unified-model-replaces-plansolve--rolling-timeline--joint)).
- **Regression test:** a synthetic snapshot where the best swap gains 0.5 pts and `ft_value=1.5` must return "roll". Raising the gain to 2.0 must return the swap.

### <a id="def-05"></a>DEF-05 · Medium · Prospective evaluation crashes instead of reporting status
- **Where:** `src/eval/prospective.py:89-92`. `main()` calls `identity(plan)`, which hashes `adapters/*/adapters.safetensors` (`:22`), before checking whether any gameweek is pending.
- **Reproduce:** a fresh clone without adapters: `python -m src.eval.prospective`.
- **Expected:** "0 of 4 reserved gameweeks are final; nothing to score" (or "adapters missing; run training"). **Actual:** `FileNotFoundError` traceback.
- **Fix:** check `todo` first and return early. Wrap the adapter hash in a `require()` with an actionable message.
- **Regression test:** a temporary ROOT with no adapters and no pending GWs → exit code 0 and the status text.

### <a id="def-06"></a>DEF-06 · Medium · Imported team overstates the budget and drops FT state
- **Where:** `src/ingest/team.py:34` (`selling_price = now_cost`), `:39` (`free_transfers=None`).
- **Reproduce:** import any team whose players have risen since purchase.
- **Expected:** selling price = purchase + floor((now − purchase)/2), and banked FTs. **Actual:** the full current price, so the optimiser can recommend unaffordable moves. FTs must be entered by hand.
- **Fix:** fetch the transfer history (public `entry/{id}/transfers`) and derive purchase prices. Infer FTs from `entry/{id}/history`, falling back to asking the user. Label the result as "inferred".
- **Regression test:** fixture history with a +0.3 rise → selling price +0.1. Feasibility is checked against the true bank.

### <a id="def-07"></a>DEF-07 · Medium · Headline gain mixes horizons and transfers
- **Where:** `src/web/app.js` result rendering (the decision headline next to "Net points vs hold").
- **Reproduce:** real GW17 data, default settings.
- **Expected:** "Make 1 transfer" shows that transfer's gain this week, and the window total is labelled as such. **Actual:** "+51.64 net points vs hold" is a 4-week, 4-transfer total placed beside a one-transfer decision (closed-loop reality: about +1.8/week).
- **Fix:** show this week's gain and the window total separately, both with a range. **Regression test:** a DOM test that the headline gain equals `weeks[0].gain`.

### <a id="def-08"></a>DEF-08 · Medium · Manual mode shows conflicting recommendations
- **Where:** `src/advisor.py` manual path vs the whole-squad suggestion in the same response.
- **Reproduce:** GW17, manual mode, replace Dominguez: "Dominguez→Slater +10.59" is shown together with "best whole-squad move Zubimendi→Gomez +28.56".
- **Expected:** one primary answer to the question asked, with the better alternative clearly framed as "a better use of your transfer". **Actual:** two equally weighted answers.
- **Fix:** present the whole-squad move as a secondary call-out. **Regression:** a snapshot test of the response schema (`primary`, `alternative`).

### <a id="def-09"></a>DEF-09 · Medium · "Edit squad" does not edit the squad
- **Where:** `src/web/app.js:903` `$("edit").onclick = () => $("bank").focus();`
- **Expected:** opens the squad editor and scrolls to it. **Actual:** focuses the bank input. On mobile the editor is ~3,000 px further down.
- **Fix:** scroll to and focus the first squad slot, or replace the editor with search-to-replace ([07](07-dashboard-wireframes.md)). **Regression:** a Playwright test that clicking "Edit squad" brings `#squad` into view.

### <a id="def-10"></a>DEF-10 · Medium · Any control change hides the results
- **Where:** `src/web/app.js:950-953` (`$("controls").oninput = … $("results").hidden = true`).
- **Expected:** the old plan stays visible (dimmed) until the new one arrives. **Actual:** results vanish on every keystroke, so comparing settings is impossible.
- **Fix:** mark the results stale instead of hiding them. Debounce and re-solve. **Regression:** a Playwright test that changing the horizon leaves `#results` visible with a `stale` class.

### <a id="def-11"></a>DEF-11 · Medium · Free-text follow-up is a regex matcher
- **Where:** `src/questions.py` and the follow-up box in `app.js`.
- **Reproduce:** "Is Salah a good captain?" → canned help text.
- **Expected:** an answer, or a clear list of the supported question forms. **Actual:** it looks like a chat box, but `resolve_question` accepts one question family ("who should I replace X with [over N weeks]"). Everything else gets the help text.
- **Fix:** replace it with structured chips ("Replace a player…", "Compare two players…") until the tool-calling assistant ([05](05-machine-learning-review.md)) exists. **Regression:** each chip produces a non-help response.

### <a id="def-12"></a>DEF-12 · Medium · Research metrics shown as product evidence
- **Where:** `src/web/run.py:150` reads `docs/metrics.json`. `src/web/index.html:276` shows "Local evaluation results".
- **Expected:** the dashboard shows forecast quality relevant to the advice (calibration, hit rate), or nothing. **Actual:** the LLM-distillation research metrics appear inside the product.
- **Fix:** remove them from the dashboard and link to an About/methodology page. **Regression:** n/a (removal).

### <a id="def-13"></a>DEF-13 · Medium · Chip planning hard-coded to season 2026
- **Where:** `src/optimiser/timeline.py:44`, `src/backtesting/planning.py:69,79`, plus research modules (`extended.py`, `reserve.py`, …).
- **Expected:** chip rules derived from the snapshot's season and event list. **Actual:** chips are rejected for any other season.
- **Fix:** derive halves from `events` (deadline of GW19). Parameterise the season in the backtests. **Regression:** a synthetic 2027 snapshot accepts a chip in GW3.

### <a id="def-14"></a>DEF-14 · Low · Uncaught exceptions drop the HTTP connection
- **Where:** `src/web/run.py:122` catches only `ValueError, TypeError, AttributeError, KeyError`.
- **Reproduce:** any `pulp.PulpSolverError`, `IndexError`, `ZeroDivisionError` or `OSError` (for example a missing solver binary) during a request.
- **Expected:** a JSON 500 with a short message. **Actual:** the handler thread dies, the socket closes, and the UI shows a generic fetch error.
- **Fix:** add a final `except Exception` → log and return 500 `{"error": "Planner failed; details in the server log"}`. **Regression:** monkeypatch `advise` to raise `RuntimeError` and assert a 500 JSON response.

### <a id="def-15"></a>DEF-15 · Low · Forecast depends on files present at run time
- **Where:** `src/forecast/rolling.py:12-22` `history_before` reads `data/raw/<season>/results/{g}.json` for g in [gw−8, gw). It also mutates the snapshot via `enrich`.
- **Effect:** the same snapshot gives different projections depending on which result files exist (GW16 was not final when GW17 was captured), and the cache cannot key on the snapshot alone.
- **Fix:** pass history explicitly (`project(snapshot, history)`), with the history hash recorded in the output. **Regression:** the same inputs produce the same hash, and adding a later result file does not change a past forecast.

### <a id="def-16"></a>DEF-16 · Low · Event "simulation" is a noisy closed form
- **Where:** `src/forecast/events.py` `simulate` (a Monte Carlo mean of independent Bernoulli draws, each player capped at 1 goal and 1 assist).
- **Effect:** the mean equals the analytic expectation plus sampling noise. The cap removes braces, the source of captaincy upside.
- **Fix:** compute the expectation analytically. If distributions are needed, use Poisson counts with team-level correlation ([03](03-data-and-forecasting.md#monte-carlo)). **Regression:** the analytic result equals the simulation mean within tolerance at N = 1e5.

## 5. Missing tests and evaluation limitations

| Gap | Risk | Add |
|---|---|---|
| HTTP server 0% covered | Silent regressions in the only UI | `http.client` tests against `serve()` on an ephemeral port: `/data`, `/advise` happy path, 400, 500, Origin rejection, CSP header |
| No JS tests | DEF-07, 09, 10 slipped through | 5–8 Playwright smoke tests in CI (demo data), plus axe-core accessibility |
| No closed-loop policy test | DEF-04 invisible to the current backtests | Port the D2 harness into `src/backtesting/closed_loop.py` with an invariant test (FT ever > 1 when gains are tiny) |
| No property tests on rules | Edge cases (5 FT, FH reversion, budget with selling prices) | `hypothesis` over random legal squads: `apply(move)` keeps legality, and the FT transition matches the rules |
| No double/blank GW data | Logic untested on real DGWs | Synthetic DGW/BGW snapshots |
| Evaluation over one season, 9–15 weeks | Underpowered ([04 §W5](04-optimisation-review.md#power)) | Multi-season replays (2023/24–2025/26 public data), and xP-based scoring to cut variance |
| Results files captured after deadlines | Possible look-ahead in derived features if any file includes later corrections | Record capture time per result file, and assert `captured_at < next deadline` for the files used in backtests |
| Forecast quality not monitored live | Drift goes unnoticed | A weekly calibration report (MAE, slope, top-decile bias) as a CI artifact |

## 6. <a id="reproduce"></a>Reproducing the diagnostics

The scripts live in the reviewer's scratch directory (not committed, so they can be ported into `src/backtesting/` as tasks in [10](10-implementation-roadmap.md)). Arguments: `d1 <out.json>`; `d2 <out.json> <clone> <squads> <procs>`; `d2b <out.json> <clone> <procs> <squads>`; `d6 <out-dir>`; `d8 <out.json> <clone>`; `proto_check <prototypes-dir> <out-dir>`. Run from inside the clone:

| ID | Script | What it measures | Runtime |
|---|---|---|---|
| D1 | `d1_forecast.py` | Projection vs `ep_next` vs PPG vs blend, GW7–15: MAE, RMSE, calibration slope/deciles, Spearman, top-k, week-clustered bootstrap | ~1 min |
| D2 | `d2_closed_loop.py` (+ `common.py`) | Closed-loop replay of 5 policies × 16 squads × GW7–15, real points, selling prices, `check_move` | ~25 min (4 processes) |
| D2b | `d2b_gap.py` | Rolling vs joint default-pool vs joint full-pool (300 s limit), 12 squads, GW16, plus horizon/hit inflation | ~12 min |
| D6 | `d6_screens.py` | Playwright screenshots and DOM metrics at 4 viewports, demo and real | ~3 min |
| D7 | Inline analysis (`ep_next == form` share, capture lead times, duplicate names) | Data quality | seconds |
| D8 | `d8_timing.py` | Latency matrix of `advise`/`timeline` | ~5 min |
| — | `proto_check.py` | Prototype pages: console errors, overflow, interactions | 30 s |

Environment recipe (Windows):
```bash
git clone <repo> clone && cd clone
python -m venv venv && venv/Scripts/pip install -r requirements/dev.txt
python -m src.ingest.run            # live capture into clone/data (respects FPL rate limits)
# pinned archive and results as described in README "Data"
export PYTHONUTF8=1 PYTHONPATH=<dir-with-resource-stub>
venv/Scripts/python -m pytest -q
venv/Scripts/python diag/d2_closed_loop.py out/d2.json . 16 4
```
