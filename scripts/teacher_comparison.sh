#!/bin/bash
# Paired local experiment. No cloud inference. Requires GW6–10, GW14 and GW15.
set -euo pipefail
arms=(rule teacher stable)
case "${1:-}" in
    --holdout) arms+=(balanced) ;;
    "") ;;
    *) echo "Usage: $0 [--holdout]" >&2; exit 2 ;;
esac
# Check before generation can replace the summary for a historical teacher log.
python - <<'PY'
from src.core import DATA, digest, read, require
from src.generation.tradeoff import splits

manifest = DATA / "synthetic/rule-tradeoff/manifest.json"
if manifest.exists():
    current = {k: digest(v) for k, v in splits(2026, 500).items()}
    require(read(manifest)["split_hashes"] == current,
            "Different saved splits. Use a separate checkout to preserve this experiment.")
PY
python -m src.eval.tradeoff pilot
python -m src.generation.tradeoff --single-pass
python -m src.generation.tradeoff
python -m src.eval.tradeoff teacher
python -m src.eval.tradeoff teacher --reverse
python -m src.eval.tradeoff student
for arm in "${arms[@]}"; do
    dataset="data/synthetic/$arm-tradeoff"
    adapter="adapters/$arm-tradeoff"
    python -m src.train.run --dataset "$dataset" --adapter "$adapter" --iters 100 --reuse
    if [ "$arm" != balanced ]; then
        python -m src.eval.tradeoff student --adapter "$adapter"
    fi
done
python -m src.eval.teacher_report --stable
if [ "${1:-}" = --holdout ]; then
    python -m src.eval.teacher_holdout
fi
