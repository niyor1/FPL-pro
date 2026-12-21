#!/bin/bash
# Use the original 500 matched labels. Never overwrite a partial training directory.
set -euo pipefail
mkdir -p outputs
for seed in 73 109; do
  for arm in rule-tradeoff stable-tradeoff; do
    name="$arm-seed$seed"
    python -m src.train.run --dataset "data/synthetic/$arm" --adapter "adapters/$name" --iters 100 --seed "$seed" --reuse 2>&1 | tee -a "outputs/$name.log"
  done
done
python -m src.eval.replicate --seeds 42 73 109
