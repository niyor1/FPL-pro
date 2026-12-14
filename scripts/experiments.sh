#!/bin/bash
# Run from the repository root with the environment active and snapshots present.
set -euo pipefail
python -m src.ingest.verify
python -m src.backtesting.run --horizon 1
python -m src.backtesting.run --horizon 4
python -m src.eval.run template --count 60
python -m src.eval.run mlx --count 60
for mode in blind fixed calculate explain; do
    python -m src.eval.run mlx --mode "$mode"
done
for engine in raw ollama teacher; do
    python -m src.eval.run "$engine"
done
python -m src.eval.run mlx --weeks 16 --mode calculate --count 30 --output outputs/calculation-base.jsonl
python -m src.generation.run --mode context --count 20
python -m src.generation.run --mode explain --count 24
python -m src.generation.run --method template --mode calculate --count 500
train_adapter() {
    if [ ! -f "adapters/$2/adapters.safetensors" ]; then
        python -m src.train.run --dataset "data/synthetic/$1" --adapter "adapters/$2" --iters "$3"
    fi
    python - "$1" "$2" "$3" <<'PY'
import sys
from src.core import read,require,CFG
source=read(f'adapters/{sys.argv[2]}/source.json')
manifest=read(f'data/synthetic/{sys.argv[1]}/manifest.json')
require(source['dataset']==manifest and source['revision']==CFG['revision'] and
        source['iters']==int(sys.argv[3]),'Adapter source mismatch. Use a separate run directory.')
PY
}
train_adapter teacher-context pilot 20
train_adapter teacher-explain explain 20
train_adapter template-calculate arithmetic 50
python -m src.eval.run mlx --adapter adapters/pilot --count 60
python -m src.eval.run mlx --adapter adapters/pilot --mode fixed
python -m src.eval.run mlx --adapter adapters/pilot --mode calculate
python -m src.eval.run mlx --adapter adapters/explain --mode explain
python -m src.eval.run mlx --weeks 16 --mode calculate --adapter adapters/arithmetic --count 30 --output outputs/calculation-adapter.jsonl
python -m src.eval.stress
python -m src.eval.stress --adapter adapters/pilot
python -m benchmarks.run baseline --reuse
python -m benchmarks.run teacher --reuse
python -m src.eval.report
