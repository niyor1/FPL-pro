# FPL-pro - Transfer-Recommendation Fine-Tuning Pipeline

Fine-tune a small open-weight LLM (Qwen3.5 + LoRA) to give Fantasy Premier League transfer advice that is **grounded in real player statistics** instead of invented numbers.

> **Status: planned / design phase.** Nothing below is implemented yet. Sections marked 🎯 are targets, not results. This README will be updated as each stage lands.

---

## Motivation

General-purpose LLMs give confident-sounding FPL advice ("Haaland has 9 goals in his last 5, with an xG of 4.2...") but frequently fabricate or misremember the numbers behind it. For a task where the *numbers are the point*, that's a real failure mode.

This project asks: **can a small, locally-trained model learn to cite the statistics it is given, rather than hallucinate them, while still producing sensible transfer recommendations?**

## Approach

1. **Collect** player data from the official FPL API and join it with expected goals/assists (xG/xA) data from a second source.
2. **Generate** realistic transfer scenarios (budget, squad, free transfers, gameweek horizon).
3. **Distil** advice from a large local teacher model (32B) into synthetic training pairs.
4. **Validate** each synthetic pair against a deterministic budget/transfer optimiser, so the training set contains only advice that is both numerically faithful and feasible under FPL rules.
5. **Fine-tune** Qwen3.5 with LoRA on the validated pairs.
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

## Components

### 1. Data pipeline
- Pulls player, team, fixture and form data from the FPL API.
- Joins with an external xG/xA dataset.
- **Name matching** is the hard part: sources disagree on accents, nicknames and spellings. Matching runs in two passes: exact (normalised) match first, then fuzzy string matching with a confidence threshold and a manual-review list for ambiguous cases.
- 🎯 Target: ~543 player records matched across sources, with match coverage and unresolved cases reported.

### 2. Scenario generator
Samples squads, budgets, free-transfer counts and gameweek windows to produce diverse prompts such as *"I have £1.5m in the bank and one free transfer; who should replace my injured midfielder?"*

### 3. Teacher generation
A local 32B model produces candidate recommendations plus the statistics it cites, given the relevant player table rows in context.

### 4. Deterministic validation
Every candidate is checked by non-LLM code:
- **Feasibility:** budget, squad size, position quotas, max-3-per-club, transfer cost.
- **Numeric faithfulness:** every statistic quoted in the response must match the source table (within rounding tolerance).
- **Optimality gap:** recommendation compared with the optimiser's best answer for the same scenario (planned: integer linear programming); low-quality advice is filtered or down-weighted.

### 5. Fine-tuning
- Base model: Qwen3.5 (size TBD based on available VRAM)
- Method: LoRA / QLoRA via Hugging Face `transformers` + `peft` (tooling to be confirmed)
- Training data: validated synthetic pairs only

### 6. Evaluation
| Metric | Definition |
|---|---|
| Numeric hallucination rate | % of cited statistics that don't match the source table |
| Feasibility rate | % of recommendations that satisfy all FPL constraints |
| Optimality gap | Points/value difference vs. the optimiser's solution |

Compared against: (a) base Qwen3.5 with the same context, (b) base Qwen3.5 without context, (c) the 32B teacher.

🎯 **Goal:** a meaningful reduction in numeric hallucination rate versus the base model. *Results: not yet measured.*

## Roadmap

- [ ] FPL API ingestion
- [ ] xG/xA source selected and ingested
- [ ] Player matching (exact + fuzzy) with coverage report
- [ ] Deterministic transfer/budget optimiser
- [ ] Numeric faithfulness checker
- [ ] Scenario generator
- [ ] Teacher-model generation + filtering
- [ ] LoRA fine-tuning run
- [ ] Evaluation harness + baseline comparison
- [ ] Write-up of results

## Planned Repository Layout

```
fpl-finetune/
├── data/
│   ├── raw/              # API + xG/xA snapshots
│   ├── processed/        # merged player table
│   └── synthetic/        # validated training pairs (JSONL)
├── src/
│   ├── ingest/           # FPL API + xG/xA loaders
│   ├── matching/         # exact + fuzzy name matching
│   ├── optimiser/        # budget/transfer solver
│   ├── generation/       # scenario sampler + teacher prompts
│   ├── validation/       # feasibility + numeric checks
│   ├── train/            # LoRA training scripts
│   └── eval/             # metrics + baselines
├── configs/
├── notebooks/
├── requirements.txt
└── README.md
```

## Getting Started *(planned)*

```bash
git clone <repo-url>
cd fpl-finetune
pip install -r requirements.txt

python -m src.ingest.run          # fetch + merge data
python -m src.generation.run      # build synthetic dataset
python -m src.train.run           # LoRA fine-tune
python -m src.eval.run            # evaluate
```

*Commands are placeholders and will change as the code is written.*

## Known Limitations / Risks

- **Snapshot staleness:** FPL data changes weekly; the model advises on the data it's given, not on live information.
- **Teacher bias:** synthetic data inherits the teacher's strategy preferences; the optimiser filter mitigates but doesn't eliminate this.
- **Name-matching errors** can silently corrupt stats for a small number of players.
- **Predictions are uncertain:** football is noisy, and "optimal" is only optimal under the optimiser's assumptions.

## Tech Stack

Python · Hugging Face Transformers · PEFT/LoRA · Qwen3.5 · local 32B teacher model · pandas · RapidFuzz (fuzzy matching) · PuLP or OR-Tools (optimiser)

## Disclaimer

Not affiliated with or endorsed by the Premier League or Fantasy Premier League. Data is used for personal, non-commercial research.

## License

TBD (MIT suggested)
