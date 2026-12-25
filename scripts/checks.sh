#!/bin/bash
# No models, manager credentials, network requests or private snapshots required.
set -euo pipefail
python -m pip check
ruff check src tests scripts benchmarks
ruff format --check src tests scripts benchmarks
node --check src/web/app.js
node --check src/web/analytics.js
bash -n scripts/experiments.sh
bash -n scripts/teacher_comparison.sh
bash -n scripts/replicate.sh
python -m pytest -q
python -m src.advisor --benchmark
