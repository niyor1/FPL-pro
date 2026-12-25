# FPL-pro

A local, read-only Fantasy Premier League transfer planner. Set a weekly transfer limit and a horizon of up to eight gameweeks. The planner chooses who to sell, who to buy and when to hold. Each week shows your starting XI, captain, bench, bank, free transfers and points spent on hits.

[Planner guide](docs/planner.md) · [Deployment](docs/deployment.md) · [Validation](docs/validation.md) · [Roadmap](ROADMAP.md) · [Release notes](CHANGELOG.md)

## Start here

Use Python 3.12 from the repository root. These commands use a macOS or Linux shell. The dashboard runs without a model, FPL account or GPU.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements/planner.txt
python -m src.web.run --demo
```

Open [127.0.0.1:8765](http://127.0.0.1:8765). The offline demo uses 40 fictional players. Try a **Transfer limit** of 2 over 4 **Gameweeks**, leave **Optimise whole squad** selected and click **Find best plan**. Scroll to **Week-by-week transfer plan**. The limit is a maximum for each normal week. The headline shows the first action. The first figure is this gameweek's gain over holding. The next covers the whole window and the transfers planned in it.

![Offline demo showing two first-week transfers and the weekly plan](docs/dashboard.png)

Open **Model analytics** in the header or visit [the analytics dashboard](http://127.0.0.1:8765/analytics) to compare forecasts, gameweek scores and simulated squads. The demo includes saved aggregate results. The [Phase 2 guide](docs/experiments.md#phase-2-and-model-analytics) explains how to enable local player rankings, replay decisions and the forward test.

## Use current FPL data

Stop the demo with Ctrl+C. In the same environment run

```bash
python -m src.ingest.run
python -m src.web.run
```

Reload the page. Edit the sample squad or import last deadline’s public picks. **Check your actual selling prices, bank, free transfers and chips** before comparing. Public import sends your team ID to FPL. The planner never asks for a password or submits transfers. Refresh the snapshot and restart the server before each deadline.

## Deploy for personal use

Run the Python server on a trusted Mac or Linux host. From a second computer, replace `user@host` with your SSH destination and keep this tunnel open.

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8765:127.0.0.1:8765 user@host
```

Open [127.0.0.1:8765](http://127.0.0.1:8765) on the client. The dashboard checks the exact browser origin. Keep port 8765 private. The [deployment guide](docs/deployment.md) covers the release ZIP, optional Linux service, refreshes and troubleshooting.

## Get a chip strategy

Select **Optimise whole squad**, tick **Recommend chips** and mark chips already played in **Chip history and settings**. Click **Find plan with chips**. The recommendation shows which chips to play, when to play them and how many points the strategy adds over a separately optimised no-chip plan. See the [chip guide](docs/planner.md#automatic-chip-strategy) for the saving value and limits.

## How to interpret a plan

- The solver compares legal squads and starting lineups against holding. It uses current projections for future weeks. When choosing, it values a saved free transfer at 1.5 points and counts each later week 10% less, so it holds when a move is not worth a transfer. Wildcard and Free Hit override the normal transfer limit.
- **Replace one player** ranks candidates by their own projected points. Check the XI comparison as the best individual score can leave the team worse off.
- Automatic substitutions and vice-captain fallback are absent. Chip scenarios are experimental. See the [known limits and planned fixes](ROADMAP.md).
- In a six-week replay with 24 simulated starting squads, the projection policy averaged 249.04 points and the local model policy averaged 248.50. This small historical test cannot establish a season-long advantage. [Methods and results](docs/validation.md)

## More

- [Train a 2025/26 player points model](docs/experiments.md#train-on-202526) and compare its one-week rankings with the dashboard forecast.
- [Planner and CLI guide](docs/planner.md) covers saved squads, chip scenarios, weekly commands and troubleshooting.
- [Experiment guide](docs/experiments.md) covers historical data, backtesting, Ollama and optional MLX training on Apple Silicon.
- [Documentation index](docs/README.md) links research, reports and project history.
- [Contributing](CONTRIBUTING.md) covers development setup and checks.

[MIT](LICENSE) for the code. External data and weights have their own terms. Independent project unaffiliated with the Premier League.
