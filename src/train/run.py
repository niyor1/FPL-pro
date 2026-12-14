"""Run a reproducible local QLoRA pilot. Never overwrite an existing adapter."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from src.core import CFG, DATA, ROOT, digest, read, require, save
from src.inference.models import checkpoint


def train(dataset, adapter, iters):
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
    require(not adapter.exists(), "Choose a new adapter directory")
    model = checkpoint()
    adapter.mkdir(parents=True)
    save(
        adapter / "source.json",
        dict(
            dataset=manifest,
            student=CFG["student"],
            revision=CFG["revision"],
            iters=iters,
        ),
    )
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
    subprocess.run(cmd, env={**os.environ, "HF_HUB_OFFLINE": "1"}, check=True)
    require((adapter / "adapters.safetensors").exists(), "Missing weights")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=DATA / "synthetic/teacher-context")
    p.add_argument("--adapter", type=Path, default=ROOT / "adapters/pilot")
    p.add_argument("--iters", type=int, default=20)
    a = p.parse_args()
    train(a.dataset, a.adapter, a.iters)
