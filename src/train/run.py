"""Run a reproducible local QLoRA pilot. Never overwrite an existing adapter."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

from src.core import CFG, DATA, ROOT, digest, read, require, save
from src.inference.models import checkpoint
from src.tracking import experiment
from src.train.checkpoint import final_weights, verify_adapter


def train(dataset, adapter, iters, *, seed=None, reuse=False):
    manifest = read(dataset / "manifest.json")
    records = [
        json.loads(line) for line in (dataset / "train.jsonl").read_text().splitlines()
    ]
    require(
        len(records) == manifest["accepted"]
        and digest(records) == manifest["train_hash"],
        "Training data differs from the validated manifest",
    )
    require(iters > 0, "Iterations must be positive")
    require(seed is None or (type(seed) is int and 0 <= seed < 2**32), "Invalid seed")
    if reuse and adapter.exists():
        verify_adapter(
            adapter,
            dataset=manifest,
            iters=iters,
            seed=seed if seed is not None else CFG["seed"],
        )
        return
    require(not adapter.exists(), "Choose a new adapter directory")
    model = checkpoint()
    adapter.mkdir(parents=True)
    source = dict(
        dataset=manifest,
        student=CFG["student"],
        revision=CFG["revision"],
        iters=iters,
        **({"training_seed": seed} if seed is not None else {}),
    )
    save(adapter / "source.json", source | dict(completed=None))
    cmd = [
        sys.executable,
        "-m",
        "mlx_lm",
        "lora",
        "--model",
        model,
        "--data",
        str(dataset),
        "--adapter-path",
        str(adapter),
        "--train",
        "--iters",
        str(iters),
        "-c",
        str(ROOT / "configs/lora.yaml"),
    ]
    # MLX writes numbered checkpoints only on a save interval.
    config = (ROOT / "configs/lora.yaml").read_text()
    if iters % yaml.safe_load(config)["save_every"]:
        cmd.extend(["--save-every", str(iters)])
    if seed is not None:
        cmd.extend(["--seed", str(seed)])
    with experiment(
        "train",
        dataset=manifest,
        student=CFG["student"],
        revision=CFG["revision"],
        adapter=str(adapter),
        iters=iters,
        training_seed=seed if seed is not None else CFG["seed"],
        config=config,
    ) as run:
        subprocess.run(cmd, env={**os.environ, "HF_HUB_OFFLINE": "1"}, check=True)
        run["completed"] = final_weights(adapter, iters)
        save(adapter / "source.json", source | dict(completed=run["completed"]))
        run["weights_bytes"] = (adapter / "adapters.safetensors").stat().st_size


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=DATA / "synthetic/teacher-context")
    p.add_argument("--adapter", type=Path, default=ROOT / "adapters/pilot")
    p.add_argument("--iters", type=int, default=20)
    p.add_argument("--seed", type=int)
    p.add_argument(
        "--reuse", action="store_true", help="Reuse only verified final weights"
    )
    a = p.parse_args()
    train(a.dataset, a.adapter, a.iters, seed=a.seed, reuse=a.reuse)
