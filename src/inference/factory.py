"""Shared model selection for the planner and evaluation tools."""

from src.core import CFG
from src.inference.models import MLX, Ollama


def engine(name, adapter=None):
    if name == "template":
        return None
    if name == "mlx":
        return MLX(adapter)
    return Ollama(CFG["teacher" if name == "teacher" else "baseline"], name != "raw")
