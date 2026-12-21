"""Shared model selection for the planner and evaluation tools."""

from pathlib import Path

from src.core import CFG
from src.inference.models import MLX, Ollama
from src.train.checkpoint import verify_adapter


def engine(name, adapter=None):
    if name == "template":
        return None
    if name == "mlx":
        if adapter and (Path(adapter) / "source.json").exists():
            verify_adapter(adapter)
        return MLX(adapter)
    return Ollama(CFG["teacher" if name == "teacher" else "baseline"], name != "raw")
