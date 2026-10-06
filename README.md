# FPL-pro - Transfer-Recommendation Fine-Tuning Pipeline

Fine-tune a small open-weight LLM (Qwen3.5 + LoRA, via Apple MLX) to give Fantasy Premier League transfer advice that is **grounded in real player statistics** instead of invented numbers. Everything runs locally on a single Apple Silicon Mac.

> **Status: planned / design phase.** Nothing below is implemented yet. Sections marked 🎯 are targets, not results. This README will be updated as each stage lands.

---

## Motivation

General-purpose LLMs give confident-sounding FPL advice ("Haaland has 9 goals in his last 5, with an xG of 4.2...") but frequently fabricate or misremember the numbers behind it. For a task where the *numbers are the point*, that's a real failure mode.

This project asks: **can a small, locally-trained model learn to cite the statistics it is given, rather than hallucinate them, while still producing sensible transfer recommendations?**

## Approach

1. **Collect** player data from the official FPL API and join it with expected goals/assists (xG/xA) data from a second source.
2. **Generate** realistic transfer scenarios (budget, squad, free transfers, gameweek horizon).
3. **Distil** advice from a large local teacher model (32B, 4-bit quantised) into synthetic training pairs.
4. **Validate** each synthetic pair against a deterministic budget/transfer optimiser, so the training set contains only advice that is both numerically faithful and feasible under FPL rules.
5. **Fine-tune** a small Qwen3.5 student with LoRA on the validated pairs.
6. **Evaluate** numeric hallucination rate and recommendation quality against baselines.

## Pipeline Overview

```
 FPL API ──┐
           ├─► match + merge ─► player table ─► scenario generator
 xG/xA ────┘   (exact + fuzzy)                         │
                                                      ▼
                                          32B teacher (local) ─► candidate advice
                                                      │
                                                      ▼
                                   deterministic optimiser + numeric checker
                                          (reject infeasible / unfaithful)
                                                      │
                                                      ▼
                                       validated SFT dataset (JSONL)
                                                      │
                                                      ▼
                                     LoRA fine-tune of Qwen3.5 ─► eval
```

## Hardware & Constraints

Developed and run entirely on a **Mac Studio (Apple M4 Max, 36GB unified memory)**. This shapes several design choices:

- **Teacher and training run as separate phases.** A 4-bit 32B model (~18-20GB) plus context leaves no room to train at the same time.
- **GPU memory is capped** by macOS at roughly 75% of RAM by default, so prompts are kept compact (only the relevant player rows are put in context).
- **Generation is slow** (rough estimate: low-to-mid teens of tokens/s for a 32B dense model; to be benchmarked), so full dataset generation is an overnight job with incremental writes.
- **Development uses a smaller, faster teacher** (e.g. a ~14B model or a mixture-of-experts model) for iteration; the 32B is reserved for the final dataset run.
- **The student is small** (roughly 1.7B-4B parameters) so training runs finish in minutes to hours rather than days.
- No CUDA, so tooling is MLX-based rather than `bitsandbytes`/CUDA-based.

## Components

### 1. Data pipeline
- Pulls player, team, fixture and form data from the FPL API.
- Joins with an external xG/xA dataset (source to be chosen; terms of use to be checked).
- **Dated snapshots:** a scheduled job saves a copy of the API data every gameweek, since the API only exposes the current state. This builds a historical dataset over time.
- **Name matching** is the hard part: sources disagree on accents, nicknames and spellings. Matching runs in two passes: exact (normalised) match first, then fuzzy string matching with a confidence threshold and a manual-review list for ambiguous cases.
- 🎯 Target: ~543 player records matched across sources, with match coverage and unresolved cases reported.

### 2. Scenario generator
Samples squads, budgets, free-transfer counts and gameweek windows to produce diverse prompts such as *"I have £1.5m in the bank and one free transfer; who should replace my injured midfielder?"*

### 3. Teacher generation
A local 4-bit quantised 32B model produces candidate recommendations plus the statistics it cites, given the relevant player table rows in context. Outputs are written to disk incrementally so a crash doesn't lose a long run.

### 4. Deterministic validation
Every candidate is checked by non-LLM code:
- **Feasibility:** budget, squad size, position quotas, max-3-per-club, transfer cost.
- **Numeric faithfulness:** every statistic quoted in the response must match the source table (within rounding tolerance).
- **Optimality gap:** recommendation compared with the optimiser's best answer for the same scenario (planned: integer linear programming); low-quality advice is filtered or down-weighted.

### 5. Fine-tuning
- Base model: Qwen3.5, smallest practical size (~1.7B-4B). *Exact size TBD: need to confirm which sizes exist and that MLX-format weights are available and supported by the current `mlx-lm` release.*
- Method: LoRA / QLoRA using `mlx-lm`'s built-in training commands
- Training data: validated synthetic pairs only
- Start with a very small student for fast iteration; scale up only once the pipeline works end to end.

### 6. Evaluation
| Metric | Definition |
|---|---|
| Numeric hallucination rate | % of cited statistics that don't match the source table |
| Feasibility rate | % of recommendations that satisfy all FPL constraints |
| Optimality gap | Points/value difference vs. the optimiser's solution |

Compared against: (a) base Qwen3.5 with the same context, (b) base Qwen3.5 without context, (c) the 32B teacher.

The **baseline is measured first**, before any training. If the base model with context already has a low hallucination rate, that changes what the project can claim.

🎯 **Goal:** a meaningful reduction in numeric hallucination rate versus the base model. *Results: not yet measured.*

## Roadmap

- [ ] Benchmark tokens/s for candidate teacher and student models on the Mac Studio
- [ ] Confirm Qwen3.5 sizes + MLX support
- [ ] Scheduled weekly FPL data snapshots
- [ ] FPL API ingestion
- [ ] xG/xA source selected and ingested
- [ ] Player matching (exact + fuzzy) with coverage report
- [ ] Deterministic transfer/budget optimiser
- [ ] Numeric faithfulness checker
- [ ] Scenario generator
- [ ] Baseline evaluation of untuned model
- [ ] Teacher-model generation + filtering
- [ ] LoRA fine-tuning run
- [ ] Evaluation harness + baseline comparison
- [ ] Write-up of results

## Planned Repository Layout

```
fpl-finetune/
├── data/
│   ├── raw/              # dated API + xG/xA snapshots
│   ├── processed/        # merged player table
│   └── synthetic/        # validated training pairs (JSONL)
├── src/
│   ├── ingest/           # FPL API + xG/xA loaders
│   ├── matching/         # exact + fuzzy name matching
│   ├── optimiser/        # budget/transfer solver
│   ├── generation/       # scenario sampler + teacher prompts
│   ├── validation/       # feasibility + numeric checks
│   ├── train/            # MLX LoRA training scripts
│   └── eval/             # metrics + baselines
├── configs/
├── notebooks/
├── tests/
├── CLAUDE.md
├── requirements.txt
└── README.md
```

## Getting Started *(planned)*

Requires an Apple Silicon Mac (developed on M4 Max, 36GB) and Python 3.10+.

```bash
git clone <repo-url>
cd fpl-finetune
pip install -r requirements.txt   # includes mlx-lm

python -m src.ingest.run          # fetch + merge data
python -m src.generation.run      # build synthetic dataset (long-running)
python -m src.train.run           # LoRA fine-tune with MLX
python -m src.eval.run            # evaluate
```

*Commands are placeholders and will change as the code is written. For long generation runs, use `caffeinate -i` to keep the Mac awake.*

## Known Limitations / Risks

- **Snapshot staleness:** FPL data changes weekly; the model advises on the data it's given, not on live information.
- **Teacher bias:** synthetic data inherits the teacher's strategy preferences; the optimiser filter mitigates but doesn't eliminate this.
- **Name-matching errors** can silently corrupt stats for a small number of players.
- **Predictions are uncertain:** football is noisy, and "optimal" is only optimal under the optimiser's assumptions.
- **Memory-bound design:** 36GB limits teacher size, context length and student size; results may not transfer to larger models.
- **MLX support for new architectures can lag**, which may constrain the choice of Qwen3.5 variant.

## Tech Stack

Python · Apple MLX / `mlx-lm` (LoRA training + inference) · Qwen3.5 (student) · local 4-bit 32B teacher model · pandas · RapidFuzz (fuzzy matching) · PuLP or OR-Tools (optimiser) · pytest

## Disclaimer

Not affiliated with or endorsed by the Premier League or Fantasy Premier League. Data is used for personal, non-commercial research.

## License
MIT
