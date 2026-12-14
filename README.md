# FPL-pro

Local Fantasy Premier League transfer planner and small-model evaluation lab for Apple Silicon.

Choose a squad, enter the **selling prices** and select a player to replace. The planner lists affordable replacements, forecasts their points and shows the change to your starting XI compared with holding. A separate whole-squad calculation can keep the transfer or choose other moves. It never submits a transfer.

The research question is whether fine-tuning a local 4B model improves the accuracy of transfer advice. In the December 2026 pilot, the model copied supplied statistics reliably but frequently made mistakes when computing balances. Python therefore checks every transfer and calculates the bank. An optional local model selects evidence for the explanation. See the [pilot report](docs/results.md) and [machine-readable results](docs/metrics.json).

## Start here

Tested on macOS arm64 with Python 3.12. From the repository root, for a new environment run

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pytest -q
python -m src.advisor --benchmark
```

The synthetic example works offline without model weights or live FPL data. It should return Carlos Holt (120), three other legal alternatives and £3.8m left. The rule for that example is highest historical points with form as a tiebreaker.

For public player data and the dashboard run

```bash
python -m src.ingest.run
python -m src.web.run
```

Open [the local planner](http://127.0.0.1:8765). It starts with a simulated squad. Edit the player lists, bank and selling prices, or load [an example squad](examples/squad.json). Select **Compare moves**. Choose a shortlist row to see weekly forecasts. Expand each lineup for the captain and starters. The recent comparisons list lives in the current tab. Save squad exports a JSON file to your device.

The server binds only to 127.0.0.1 and uses the snapshot loaded at startup. Restart after capturing fresh data. Stop it with Ctrl+C. For historical replay pass a processed JSON file with `--snapshot`. The standalone dashboard uses deterministic explanations and requires no model service.

## Command line

```bash
python -m src.advisor
python -m src.advisor --squad examples/squad.json --out 460 --horizon 4 --limit 2
python -m src.advisor --squad examples/squad.json --ask 'Who should I replace Willock with for 3 weeks?'
python -m src.advisor --squad examples/squad.json --json
```

A squad has a season, 15 distinct picks with FPL IDs and selling prices, a bank balance, free transfers and an optional outgoing ID. Prices in JSON use integer tenths of £1m. A selling price of 50 means £5.0m. The web form uses £m. When changing an owned player the form defaults to market price, so check the actual selling price. Question support recognises replacement requests using a unique owned display name or #ID and an optional number of weeks.

The single-player view assumes the specified sale. The whole-squad solver allows zero to five transfers now, selects a legal XI and captain for each week, and subtracts four points per extra transfer. A negative gain in the forced view favours holding. The planner only buys selectable players with status `a`. It does not simulate future moves, chip play, vice-captain fallback, automatic substitutions, future price changes or future free-transfer accrual.

## Data and historical replay

```bash
python -m src.ingest.run archive
python -m src.ingest.run results --season 2026
python -m src.ingest.verify
python -m src.backtesting.run --horizon 1
python -m src.backtesting.run --horizon 4
```

- Live data comes from the [official player feed](https://fantasy.premierleague.com/api/bootstrap-static/) and [fixtures](https://fantasy.premierleague.com/api/fixtures/). Expected goals and assists already exist on the player rows. There is no external merge in the default pipeline.
- Archive mode uses a pinned [public snapshot archive](https://github.com/eicyer/fpl-snapshots) for 2026/27 GW6–15 and includes the archive’s preliminary GW16 capture. It chooses the last available capture before each deadline. Results mode downloads only finalised gameweeks for the current season. Save these locally before a season rolls over.
- Raw captures, final outcomes and processed tables are in `data/raw` and `data/processed`. Verification rebuilds every processed table from raw inputs. Backtests train only on earlier completed windows. Each replay saves the evaluated squads, predictions' selected players and outcomes in `outputs/`.
- For a separate source audit, run `python -m src.matching.run players.csv` on a CSV with columns `name,team` using FPL short club codes. Ambiguous and fuzzy matches stay in a review list in `outputs/matches.json`.
- Both pre-deadline inputs and completed outcomes are required to backtest. A new checkout cannot reconstruct private historical selling prices. Historical squads are simulations.

### Optional macOS capture job

```bash
python -m src.ingest.schedule
launchctl print gui/$(id -u)/local.fpl-pro.capture
python -m src.ingest.schedule --remove
```

The first command installs a user LaunchAgent. The second inspects it. The third removes it. It checks every ten minutes while logged in and captures when data is six hours old, or 15 minutes old in the final hour. The Mac must be awake and online. Logs go to `outputs/capture.log` and `outputs/capture.err`. It does not run training or collect private squads.

## Local models

The [configuration](configs/default.yaml) records Ollama model tags, the pinned MLX revision and the deterministic seed. The pilot used the installed Qwen3.8-27B teacher. The 4B student was Qwen3.5 in both runtimes. Ollama and MLX weights are separate.

For a fresh machine, install [Ollama](https://ollama.com) and obtain the models needed for the chosen experiments. The following commands download several GB each.

```bash
ollama pull qwen3.5:4b
ollama pull qwen3.8:27b
python -c 'from huggingface_hub import snapshot_download; from src.core import CFG; snapshot_download(CFG["student"],revision=CFG["revision"])'
```

MLX loads from the local cache. Use `python -m src.advisor --model mlx` for the untuned model, or `--model ollama` for the local Ollama student. Once the explanation adapter exists, launch the model-assisted dashboard with

```bash
python -m src.web.run --model mlx --adapter adapters/explain
```

The explanation model selects one verified sentence and returns structured numeric evidence. The validator checks the ID, post-transfer balance, season points, form, xG, projected points and the entire sentence. Invalid responses fall back to a template. The model never controls transfer execution.

## Reproduce the experiments

Complete the data and model setup first. The arithmetic comparison uses the latest saved pre-deadline GW16 capture. The pilot used a later capture than the archive, so check the snapshot hashes when comparing results.

```bash
python -m src.eval.run mlx --count 60
python -m src.generation.run --count 20
python -m src.train.run --adapter adapters/pilot --iters 20
python -m src.eval.run mlx --adapter adapters/pilot --count 60
python -m benchmarks.run baseline
python -m src.eval.report
```

Run `caffeinate -i bash scripts/experiments.sh` for the complete pilot matrix, including the separate explanation and arithmetic adapters. Run the teacher separately from training on memory-constrained machines. The script does this sequentially. Input-keyed JSONL logs allow resumed inference. Existing adapter directories are protected from accidental overwrite. A partial training directory needs a new path or explicit recovery.

- `src/generation` builds simulated legal scenarios and validated chat JSONL. Training, validation and testing use distinct deadlines.
- `src/train` uses the [MLX LoRA configuration](configs/lora.yaml). Training masks the prompt, targets the last eight blocks and keeps the base checkpoint frozen.
- `src/eval` scores each attempted answer, including failures. The report verifies paired inputs and exports aggregate results only.
- Local outputs, model weights, adapters, synthetic data and files ending in `.local.json` are ignored by Git. Keep personal squads out of version control.

## Quality checks and references

Run `python -m pytest -q` for offline tests. For the optional browser regression, install Playwright and Chromium in a separate test environment with `python -m pip install playwright` and `python -m playwright install chromium --only-shell`. With the GW16 dashboard running at the default address, run `python scripts/check_browser.py` from the repo root. Add `--model` to check verified model evidence on the model-assisted server.

For development install `ruff==0.14.10` and run `ruff check src tests benchmarks/run.py` and `ruff format --check src tests benchmarks/run.py`.

[Implementation record](PROGRESS.md) · [Initial project review](docs/project-review.md) · [Research and related work](docs/related-work.md) · [Pilot results](docs/results.md)

MIT for this project's code. External datasets and model weights have their own terms. Independent research project with no affiliation to the Premier League.
