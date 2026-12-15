#!/bin/bash
# Use the original 500 matched labels. Never overwrite a partial training directory.
set -euo pipefail
mkdir -p outputs
for seed in 73 109; do
  for arm in rule-tradeoff stable-tradeoff; do
    name="$arm-seed$seed"
    if [[ ! -f "adapters/$name/0000100_adapters.safetensors" ]]; then
      python -m src.train.run --dataset "data/synthetic/$arm" --adapter "adapters/$name" --iters 100 --seed "$seed" >"outputs/$name.log" 2>&1
    fi
    cmp "adapters/$name/0000100_adapters.safetensors" "adapters/$name/adapters.safetensors"
  done
done
python -m src.eval.replicate --seeds 42 73 109
