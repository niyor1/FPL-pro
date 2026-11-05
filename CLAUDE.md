# CLAUDE.md - FPL-pro

## Project Overview
Fine-tune a small open-weight LLM (Qwen3.5 + LoRA, via Apple MLX) to give Fantasy Premier League transfer advice grounded in real player statistics. Runs locally on Apple Silicon Mac only.

## Architecture
- **Data pipeline**: Ingest FPL API + xG/xA data, merge player records
- **Scenario generator**: Create diverse transfer scenarios
- **Teacher model**: Local 4-bit 32B model generates candidate recommendations
- **Validation**: Deterministic checks for feasibility and numeric faithfulness
- **Training**: LoRA fine-tuning of small Qwen3.5 student model
- **Evaluation**: Compare hallucination rate and recommendation quality

## Code Structure
```
src/
├── ingest/       # FPL API + xG/xA data loaders
├── matching/     # Exact + fuzzy player name matching
├── optimiser/    # Budget/transfer ILP solver
├── generation/   # Scenario sampler + teacher prompts
├── validation/   # Feasibility + numeric faithfulness checks
├── train/        # MLX LoRA training scripts
└── eval/         # Metrics computation + baseline comparison
```

## Constraints
- Apple Silicon Mac only (M4 Max, 36GB RAM)
- No CUDA, use MLX ecosystem
- GPU memory capped at ~75% of RAM by default
- Long-running generation runs should use `caffeinate -i`

## Dependencies
See requirements.txt for full list. Key packages: mlx-lm, pandas, RapidFuzz, PuLP/ortools

## Testing
Run tests with: pytest tests/ -v
