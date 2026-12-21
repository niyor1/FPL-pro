"""Verify that saved MLX weights belong to a completed training run."""

from hashlib import sha256
from pathlib import Path

from src.core import CFG, read, require


def final_weights(adapter, iters):
    latest = adapter / "adapters.safetensors"
    checkpoint = adapter / f"{iters:07d}_adapters.safetensors"
    require(
        latest.is_file() and checkpoint.is_file() and latest.stat().st_size,
        f"Incomplete adapter in {adapter}. Move it aside and retrain.",
    )
    checksum = sha256(latest.read_bytes()).hexdigest()
    require(
        checksum == sha256(checkpoint.read_bytes()).hexdigest(),
        f"Weights differ from step {iters} in {adapter}. Restore the final weights.",
    )
    return dict(step=iters, sha256=checksum)


def verify_adapter(adapter, *, dataset=None, iters=None, seed=None):
    adapter = Path(adapter)
    path = adapter / "source.json"
    require(path.is_file(), f"Missing source in {adapter}. Move it aside and retrain.")
    source = read(path)
    steps = source.get("iters")
    require(
        type(steps) is int
        and steps > 0
        and source.get("student") == CFG["student"]
        and source.get("revision") == CFG["revision"]
        and (dataset is None or source.get("dataset") == dataset)
        and (iters is None or steps == iters)
        and (seed is None or source.get("training_seed", CFG["seed"]) == seed),
        f"Adapter source mismatch in {adapter}. Choose a new adapter directory.",
    )
    # Legacy runs only recorded the requested steps. Require independent evidence
    # from the numbered checkpoint before accepting them.
    if "completed" in source:
        require(
            source["completed"],
            f"Incomplete adapter in {adapter}. Move it aside and retrain.",
        )
    weights = final_weights(adapter, steps)
    if "completed" in source:
        require(source["completed"] == weights, f"Adapter changed in {adapter}")
    return source
