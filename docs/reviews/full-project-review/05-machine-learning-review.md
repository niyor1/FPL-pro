# 05 · Machine learning and LLM review

[Index](README.md) · Evidence: `src/inference`, `src/train`, `src/generation`, `src/validation`, `src/eval`, `configs/lora.yaml`, and committed results `docs/replication.json`, `docs/teacher.json`, `docs/teacher-holdout.json`, `docs/metrics.json`, `docs/offline-evaluation.json` and `docs/improvements.json`. No model was run in this review (no MLX, Ollama or adapters on the review machine). All numbers below are recomputed from the committed JSON.

## 1. Verified configuration

| Item | Brief says | Code says | Note |
|---|---|---|---|
| Teacher | Qwen3.8-27B | `qwen3.8:27b` via Ollama (`configs/default.yaml`) | Matches. Run through Ollama, not MLX. |
| Student | Qwen3.5-4B | `mlx-community/Qwen3.5-4B-MLX-4bit` at a pinned revision | Matches. 4-bit, so this is QLoRA in effect. |
| LoRA | QLoRA | rank 8, scale 16, dropout 0, **8 layers**, q/v proj plus `linear_attn.in_proj_qkv`, lr 5e-5, batch 1, max seq 512, prompt masked | `configs/lora.yaml` |
| Iterations | n/a | 20 (pilot), 50 (arithmetic), **100** (trade-off arms) from 500 examples | Less than one epoch at batch size 1 |
| Training data | Synthetic | Real player cards, simulated squads, GW6–9 train, GW10 valid, GW14–15/16 test | `generation/tradeoff.py:31-40` |
| Output validation | Deterministic | Yes. Every model output is parsed and checked against Python-computed cards. Failures fall back to a fixed rule. | `validation/tradeoff.py:123-135` |

## 2. What the LLM actually does in the product

The production use is narrower than the project framing suggests:

1. It runs **only** in "Replace one player" mode, and **only** if the server was started with `--model`. It never runs in the default whole-squad mode.
2. Python ranks the replacements, computes every number and builds the runner-up comparison.
3. When the runner-up beats the choice on **two or more** of {bank, form, season xG, season points}, the model chooses **which one** to mention. That is a 2–4-way classification. With zero or one option, Python answers directly (`validation/tradeoff.py:125-127`).
4. Python renders the chosen sentence (`render()`). The model writes no user-visible text.

**Measured reach:** on the reserved sample, 16/100 cases had multiple valid options (`replication.json`), and 47/100 and 41/100 on the other test sets. Across three seeds the trained student changed the displayed sentence relative to the fixed rule in **1 of 100 cases per seed** (`changed_after_checks: 1`).

So the deployed LLM decides the wording of one comparison sentence in roughly 1% of manual-mode recommendations. The 27B teacher, the distillation pipeline, three adapters, a reserved test and a blind-review harness exist to support that.

## 3. The ten questions

**1. Has fine-tuning produced a measurable improvement?** On the task it was trained for (emit a valid metric label), yes against the untuned base: 52 → 83–91 on GW14–15 (`teacher.md`). On whether teacher labels beat rule labels, **no**. Across seeds 42/73/109 the teacher-trained student scored 90/84/62 against the rule-trained 77/91/69, for totals of 236 vs 237 of 300. On the product's behaviour, **effectively no**: the fallback rule already achieves 100% support by construction, so fine-tuning cannot raise correctness. It only changes which correct sentence is shown, and that changed in 1/100 cases.

**2. Is the 27B teacher providing useful supervision?** No evidence that it is. The teacher was order-sensitive: it switched preference in **18 of 47** multi-option cases when the options were reversed (`teacher.md`). That led to the two-order agreement filter, which discards 84 of 269 labels. There is no ground truth for "most useful advantage", so its labels encode the teacher's stylistic prior, not FPL knowledge. The prompt even tells the teacher to "consider flexibility, the size of the difference and the forecast horizon", none of which are scored.

**3. Does the student generalise?** It generalises format, not judgement. Raw support on new GW16 players ranged from 60 to 94 across arms (`teacher-holdout.json`). Seed variance alone moved the rule arm from 69 to 91. **Training-seed variance (±11 pp) exceeds the treatment effect.** Each per-seed bootstrap interval excludes zero (seed 42: +13 pp [3, 22]; seeds 73 and 109: −7 pp) yet flips sign between seeds. Intervals that ignore training randomness are not valid evidence for an adapter-level claim.

**4. Is the teacher introducing bias?** Yes, measurably. The two-order dataset contains bank 271 times and xG **0** times in 500 labels (`offline-evaluation.md`). The "balanced" fix scored 60/100 on GW16. The teacher prefers bank, Python's rule prefers bank first too, and neither preference has been validated with users.

**5. Do the metrics measure meaningful capabilities?** Partly. "Supported" means "a true statement". It does not mean useful, and it does not measure forecasting or decision skill. The project acknowledges this. The 1,000-case synthetic challenge (`eval/challenge.py`) measures arithmetic and format-following on toy facts. The 4B scored 24/100 and the 27B 39/100 (`improvements.md`). That is informative about why the LLM must not do arithmetic. It is not informative about product value.

**6. Do deterministic fallbacks hide poor model performance?** In the product, yes by design, and the docs are candid about it. The *raw* model metrics are reported separately, and that is the right practice. The risk is presentational: "600/600 checked outputs used supported facts" (`validation.md`) is true only because the checker replaces the model's unsupported outputs.

**7. Would more training data help?** Not with the current target. The label is a matter of taste with no ground truth, and the deployed decision space is 2–4 options. More data would tighten imitation of the teacher's prior. No hypothesis connects that to user value. **Do not scale.**

**8. Could prompting achieve similar results?** It already does. The untuned Ollama 4B passed 18/20 and the 27B 20/20 with a JSON schema on the original selection task (`results.md`). For the trade-off label, a deterministic rule achieves 100% support. A two-line prompt plus constrained decoding would be indistinguishable to a user.

**9. Is the Python/LLM split appropriate?** The *direction* is right: Python owns legality, arithmetic and ranking. The *allocation* is wrong. The LLM was given the least valuable job in the system (picking one of ≤4 pre-verified sentences). The valuable language jobs are left to brittle regex code: `questions.py` parses "replace X for N weeks" with a regex, and the follow-up box (`app.js:340-524`) is a hand-written regex intent matcher. It answered my test question "Is Salah a good captain?" with a canned help string.

**10. What ML experiments should come next?** Stop the distillation line after the pre-registered GW20–23 run. Redirect ML effort to the **forecasting model**, where the measurable value is (see [03](03-data-and-forecasting.md)), and to a **tool-calling assistant** evaluated on task success (below).

## 4. Verdict on the teacher/student programme

| Option | Cost | Expected value | Recommendation |
|---|---|---|---|
| Continue distillation (bigger teacher or data) | High (GPU hours, maintenance, frozen-lock constraints on product code) | ~0: correctness capped by fallback, 1% surface | **Stop** |
| Finish the pre-registered GW20–23 test, then archive | Low: inference only, ~1 min per arm | Scientific closure and portfolio integrity | **Do it**, from a vendored frozen copy |
| Delete the LLM path from the product | Low | Simplifies `advisor.py` and removes the lock coupling | **Yes**, after the GW20–23 run |
| Tool-calling assistant over the planner API | Medium | Real UX value, testable | **Replace with this** |

The distillation work is not wasted. It is a rigorous small study that reached a clear answer: *on this task, distilling a 27B teacher's preferences into a 4B student did not beat a fixed rule, and training-seed variance dominates.* Write it up as a negative result (see [10](10-implementation-roadmap.md), task ML-01) and move on.

## 5. Where an LLM would add value

Ranked by value to a manager and by how testable each is:

1. **Natural-language constraints → solver parameters** (highest leverage). "Keep Salah and Haaland, no hits this week, I'm wildcarding in GW24, avoid Spurs defenders." The LLM emits a JSON constraint object validated against a schema (`locks`, `bans`, `max_hits`, `chip_plan`, `horizon`, `risk`). Python solves. This is objectively scoreable: build 300 utterance → constraint-object pairs and measure exact-match F1. A 4B model with constrained decoding is likely sufficient. **Use the Mac's 27B teacher here** to generate paraphrases, then verify each pair by parsing it and checking against the gold object. This is distillation with a verifiable target, unlike the current task.
2. **Tool-calling Q&A over the plan.** Tools: `get_plan()`, `compare(a,b)`, `player_projection(id)`, `what_if(action)`, `fixtures(team, n)`. The model answers "Why not Palmer?" by calling `what_if(buy=Palmer)` and quoting the returned numbers. Evaluate with a scripted question set where the correct answer is computable (numeric exact match on cited values, plus tool-call correctness). This replaces `questions.py` and the regex follow-ups.
3. **Uncertainty narration.** Once the forecast produces intervals or distributions, generate one-line risk notes ("70% to start; 25% chance of <2 pts"). Verify every number against the payload with the existing claim checker, which is reusable here.
4. **Plan diffing.** Explain how plan A differs from plan B (transfers, captaincy, bank and timing). Deterministic templates may suffice, so test whether users prefer LLM phrasing before building it.

RAG over news or press conferences is tempting, but it is a data-licensing and freshness problem before it is an ML problem. Defer it.

**Preference optimisation (DPO/ORPO)** is only justified once real user preference data exists. The project has zero human ratings. Do not start it.

## 6. Recommended ML experiments, with hypotheses

| ID | Hypothesis | Baseline | Metric | Decision rule |
|---|---|---|---|---|
| ML-E1 | A 4B model with JSON-schema constrained decoding maps manager utterances to solver constraints at ≥95% exact match | Regex parser (`questions.py`) and zero-shot 27B | Exact-match on 300 held-out utterances (written by a person, not generated) | Ship if ≥95% and it beats regex on coverage |
| ML-E2 | LoRA on 2k teacher-paraphrased, programmatically verified utterances lifts the 4B from zero-shot to ≥95% | Zero-shot 4B | Same | Train only if E1 zero-shot is <95% |
| ML-E3 | A tool-calling 4B answers ≥90% of scripted plan questions with correct cited numbers | Template answers | Numeric claim accuracy and task success | Ship behind a flag |
| ML-E4 (forecast) | A team-strength Poisson model plus a minutes model improves top-k realised points by ≥0.2/pick vs the current projection over ≥15 gameweeks | Current `project()` | Top-k realised per position, MAE and calibration slope, clustered by GW | See [03](03-data-and-forecasting.md) |

## 7. Evaluation-method corrections for any future model claim

- Treat **training seed** as a random effect. Report mean ± sd over at least 5 seeds, and bootstrap over both cases and seeds.
- Cluster by **player pair** (already done) **and** by gameweek.
- Pre-register the decision rule. The GW20–23 protocol does this well and should be copied for forecast experiments.
- Report "model changed the user-visible output" as the primary product metric for any LLM component. If it is ≤5%, the component needs a UX justification, not an accuracy one.

## 8. Gap in the frozen-protocol lock

`configs/final-lock.json` hashes 7 modules: `validation/tradeoff`, `generation/scenarios`, `generation/tradeoff`, `forecast/model`, `forecast/availability`, `optimiser/rules` and `inference/models`. The scoring path (`eval/prospective.py`) also imports, directly or transitively, `core.py`, `ingest/run.py`, `ingest/verify.py`, `eval/tradeoff.py`, `eval/offline.py`, `eval/reserve.py`, `generation/run.py`, `validation/claims.py` and `validation/explanation.py`. None of these is hashed. An edit to any of them (for example the interval code in `eval/offline.py` or case selection in `ingest/run.py`) could change the GW20–23 result **without failing the lock check**. The earlier engineering review noted in general terms that "other dependencies … are outside that hash". This review lists the modules concerned. The gap is unchanged at `554c7dc`.

- **Severity:** Medium (integrity of the one pre-registered result).
- **Fix (after scoring, or as a separate check that does not modify locked files):** hash the transitive closure of `src` imports from `eval/prospective.py` (`modulefinder`, or walking `ast` imports), and record the commit SHA of the scoring run.
- **Until then:** do not edit those modules before GW20–23 are scored ([10 §5](10-implementation-roadmap.md#5-ordering-constraints-and-risks)).
