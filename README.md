# FPL Transfer-Recommendation Fine-Tuning Pipeline

Fine-tune a small open-weight LLM (Qwen3.5-4B + LoRA, via Apple MLX) to give Fantasy Premier League transfer advice that is **grounded in real player statistics** instead of invented numbers. Training data is distilled from a larger local teacher (Qwen3.5-27B) and filtered by a deterministic optimiser. Everything runs locally on a single Apple Silicon Mac.

> **Status: planned / early setup.** The pipeline is not implemented yet. Sections marked 🎯 are targets, not results. This README will be updated as each stage lands.

---

## Motivation

General-purpose LLMs give confident-sounding FPL advice ("Haaland has 9 goals in his last 5, with an xG of 4.2...") but frequently fabricate or misremember the numbers behind it. For a task where the *numbers are the point*, that's a real failure mode.

This project asks: **can a small, locally-trained model learn to cite the statistics it is given, rather than hallucinate them, while still producing sensible transfer recommendations?**

## Approach

1. **Collect** player data from the official FPL API and join it with expected goals/assists (xG/xA) data from a second source.
2. **Generate** realistic transfer scenarios (budget, squad, free transfers, gameweek horizon).
3. **Distil** advice from the teacher model (Qwen3.5-27B, served locally via Ollama) into synthetic training pairs.
4. **Validate** each pair with deterministic code: a budget/transfer optimiser and a numeric-faithfulness checker. Only advice that is both feasible under FPL rules and numerically accurate enters the training set.
5. **Fine-tune** the student (Qwen3.5-4B) with LoRA using `mlx-lm`.
6. **Evaluate** numeric hallucination rate and recommendation quality against baselines.

## Pipeline Overview

```
 FPL API ──┐
           ├─► match + merge ─► player table ─► scenario generator
 xG/xA ────┘   (exact + fuzzy)                         │
                                                      ▼
                                     Qwen3.5-27B teacher (Ollama) ─► candidate advice
                                                      │
                                                      ▼
                                   deterministic optimiser + numeric checker
                                          (reject infeasible / unfaithful)
                                                      │
                                                      ▼
                                       validated SFT dataset (JSONL)
                                                      │
                                                      ▼
                              LoRA fine-tune of Qwen3.5-4B (MLX) ─► eval
```

## Hardware & Model Setup

Developed on a **Mac Studio (Apple M4 Max, 36GB unified memory)**, accessed over SSH. This shapes the design:

| Role | Model | Runtime | Notes |
|---|---|---|---|
| Teacher | Qwen3.5-27B (quantised) | Ollama | Generates synthetic training pairs via the local HTTP API |
| Baseline | Qwen3.5-4B (quantised) | Ollama | The "untuned" model used for baseline evaluation |
| Student | Qwen3.5-4B (MLX / HF weights) | `mlx-lm` | Separate copy used for LoRA training; Ollama's GGUF files can't be trained with MLX |

Constraints and decisions:
- **Teacher and training run as separate phases.** The 27B model plus context leaves no memory headroom to train at the same time.
- **Compact prompts.** macOS caps GPU memory at roughly 75% of RAM by default, so only the relevant player rows are put in context.
- **Generation is slow** and runs as an overnight job inside `tmux` with `caffeinate -i`, writing outputs to disk incrementally so a crash or dropped SSH session loses nothing.
- **Qwen3.5 thinking mode** must be controlled (disabled or stripped) during generation so training pairs don't contain unintended reasoning text.
- No CUDA, so training tooling is MLX-based.
- *To confirm:* that the Qwen3.5-4B MLX weights load and train under the installed `mlx-lm` version. New architectures can lag in support.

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
Qwen3.5-27B produces candidate recommendations plus the statistics it cites, given the relevant player table rows in context. Start with ~20 examples reviewed by hand before scaling up.

### 4. Deterministic validation
Every candidate is checked by non-LLM code:
- **Feasibility:** budget, squad size, position quotas, max-3-per-club, transfer cost.
- **Numeric faithfulness:** every statistic quoted in the response must match the source table (within rounding tolerance).
- **Optimality gap:** recommendation compared with the optimiser's best answer for the same scenario (integer linear programming); low-quality advice is filtered or down-weighted.

### 5. Fine-tuning
- Base model: Qwen3.5-4B (instruct variant preferred for chat-style fine-tuning; to be confirmed)
- Method: LoRA / QLoRA using `mlx-lm`'s training commands
- Training data: validated synthetic pairs only
- Optionally fuse the adapters and convert back to GGUF to serve the tuned model through Ollama.

### 6. Evaluation
| Metric | Definition |
|---|---|
| Numeric hallucination rate | % of cited statistics that don't match the source table |
| Feasibility rate | % of recommendations that satisfy all FPL constraints |
| Optimality gap | Points/value difference vs. the optimiser's solution |

Compared against: (a) base Qwen3.5-4B with the same context, (b) base Qwen3.5-4B without context, (c) the Qwen3.5-27B teacher.

The **baseline is measured first**, before any training. If the base model with context already has a low hallucination rate, that changes what the project can claim.

🎯 **Goal:** a meaningful reduction in numeric hallucination rate versus the base 4B model. *Results: not yet measured.*

## Roadmap

- [x] Project scaffold (folders, CLAUDE.md, .gitignore, requirements)
- [ ] Environment check + virtual environment + dependencies installed
- [ ] Manual benchmarking of teacher and student speed (tokens/s)
- [ ] Confirm Qwen3.5-4B MLX weights load under `mlx-lm`
- [ ] Scheduled weekly FPL data snapshots
- [ ] FPL API ingestion
- [ ] xG/xA source selected and ingested
- [ ] Player matching (exact + fuzzy) with coverage report
- [ ] Deterministic transfer/budget optimiser
- [ ] Numeric faithfulness checker
- [ ] Scenario generator
- [ ] Baseline evaluation of the untuned 4B model
- [ ] Teacher generation + filtering
- [ ] LoRA fine-tuning run
- [ ] Evaluation harness + baseline comparison
- [ ] Write-up of results

## Repository Layout

```
FPL-pro/
├── benchmarks/           # manual speed/memory benchmarks
├── configs/
├── data/
│   ├── raw/              # dated API + xG/xA snapshots (gitignored)
│   ├── processed/        # merged player table
│   └── synthetic/        # validated training pairs (JSONL)
├── notebooks/
├── src/
│   ├── ingest/           # FPL API + xG/xA loaders
│   ├── matching/         # exact + fuzzy name matching
│   ├── optimiser/        # budget/transfer solver
│   ├── generation/       # scenario sampler + teacher prompts
│   ├── validation/       # feasibility + numeric checks
│   ├── train/            # MLX LoRA training scripts
│   └── eval/             # metrics + baselines
├── tests/
├── CLAUDE.md
├── LICENSE
├── README.md
└── requirements.txt
```

## Getting Started

Requires an Apple Silicon Mac, Python 3.10+, and [Ollama](https://ollama.com) with the teacher and baseline models pulled.

```bash
git clone <repo-url>
cd FPL-pro
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

ollama pull qwen3.5:27b
ollama pull qwen3.5:4b
```

Pipeline commands (placeholders, will change as code is written):

```bash
python -m src.ingest.run          # fetch + merge data
python -m src.generation.run      # build synthetic dataset (long-running; use tmux + caffeinate -i)
python -m src.train.run           # LoRA fine-tune with MLX
python -m src.eval.run            # evaluate
```

## Known Limitations / Risks

- **Snapshot staleness:** FPL data changes weekly; the model advises on the data it's given, not on live information.
- **Teacher bias:** synthetic data inherits the teacher's strategy preferences; the optimiser filter mitigates but doesn't eliminate this.
- **Name-matching errors** can silently corrupt stats for a small number of players.
- **Predictions are uncertain:** football is noisy, and "optimal" is only optimal under the optimiser's assumptions.
- **Memory-bound design:** 36GB limits teacher size, context length and student size; results may not transfer to larger models.
- **MLX support for new architectures can lag**, which may constrain the student model choice.

## Tech Stack

Python · Apple MLX / `mlx-lm` (LoRA training) · Ollama (teacher + baseline serving) · Qwen3.5 (4B student, 27B teacher) · pandas · RapidFuzz (fuzzy matching) · PuLP (optimiser) · pytest

## Disclaimer

Not affiliated with or endorsed by the Premier League or Fantasy Premier League. Data is used for personal, non-commercial research.

## License

MIT