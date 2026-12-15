"""Paired order and exclusion checks using the same frozen scenarios."""

import argparse
from pathlib import Path

from src.core import OUT, require, save
from src.eval.run import evaluate
from src.generation.scenarios import cases
from src.inference.factory import engine


def variants(case):
    cards = case["cards"]
    require(len(cards) > 1, "Need an alternative")
    yield case
    yield case | {"cards": cards[::-1]}
    remaining = [r for r in cards if r != case["best"]]
    best = min(remaining, key=lambda r: (-r["xp"], -r["form"], -r["bank"], r["id"]))
    yield case | {"cards": remaining, "best": best}


def run(adapter, count):
    model = engine("mlx", adapter)
    label = "stress-adapter" if adapter else "stress-base"
    items = [v for c in cases(2026, [14, 15], count) for v in variants(c)]
    try:
        rows = evaluate(model, items, "context", OUT / (label + ".jsonl"))
    finally:
        model.close()
    flags = [r["metrics"]["success"] for r in rows]
    result = {
        key: sum(flags[i::3])
        for i, key in enumerate(["original", "reverse_order", "leader_removed"])
    }
    result.update(
        n=count, all_three=sum(all(flags[i : i + 3]) for i in range(0, len(flags), 3))
    )
    save(OUT / (label + ".breakdown.json"), result)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--count", type=int, default=20)
    a = parser.parse_args()
    run(a.adapter, a.count)
