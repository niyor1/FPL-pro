#!/bin/bash
# Paired local experiment. No cloud inference. Requires GW6–10, GW14 and GW15.
set -euo pipefail
arms=(rule teacher stable)
case "${1:-}" in
    --holdout) arms+=(balanced) ;;
    "") ;;
    *) echo "Usage: $0 [--holdout]" >&2; exit 2 ;;
esac
python -m src.eval.tradeoff pilot
python -m src.generation.tradeoff --single-pass
python -m src.generation.tradeoff
python -m src.eval.tradeoff teacher
python -m src.eval.tradeoff teacher --reverse
python -m src.eval.tradeoff student
for arm in "${arms[@]}"; do
    dataset="data/synthetic/$arm-tradeoff"
    adapter="adapters/$arm-tradeoff"
    if [ ! -d "$adapter" ]; then
        python -m src.train.run --dataset "$dataset" --adapter "$adapter" --iters 100
    fi
    python - "$dataset" "$adapter" <<'PY'
import sys
from src.core import CFG, read, require
manifest = read(sys.argv[1] + "/manifest.json")
source = read(sys.argv[2] + "/source.json")
require(source == dict(dataset=manifest, student=CFG["student"], revision=CFG["revision"], iters=100),
        "Existing adapter does not match this experiment")
PY
    if [ "$arm" != balanced ]; then
        python -m src.eval.tradeoff student --adapter "$adapter"
    fi
done
python -m src.eval.teacher_report --stable
if [ "${1:-}" = --holdout ]; then
    python -m src.eval.teacher_holdout
fi
