"""Check readiness or run the predeclared comparison after all four deadlines."""

import argparse
import json
from datetime import datetime
from hashlib import sha256

from src.core import CFG, OUT, ROOT, digest, now, read, require, save
from src.eval.offline import interval, pair
from src.eval.reserve import final_protocol
from src.eval.tradeoff import evaluate
from src.generation.scenarios import frozen_sampling
from src.generation.tradeoff import split
from src.inference.models import MLX
from src.ingest.run import history, load
from src.ingest.verify import verify
from src.validation.tradeoff import prompt


def locked_source(name):
    if name == "generation/scenarios":
        name = "generation/frozen_scenarios"
    return ROOT / "src" / (name + ".py")


def identity(plan):
    weights = {
        arm: sha256(
            (ROOT / "adapters" / arm / "adapters.safetensors").read_bytes()
        ).hexdigest()
        for arm in plan["adapters"]
    }
    files = [
        "validation/tradeoff",
        "generation/scenarios",
        "generation/tradeoff",
        "forecast/model",
        "forecast/availability",
        "optimiser/rules",
        "inference/models",
    ]
    return dict(
        plan=digest(plan),
        revision=CFG["revision"],
        weights=weights,
        code={k: sha256(locked_source(k).read_bytes()).hexdigest() for k in files},
    )


def pending(plan, paths, clock):
    return [
        g
        for g in plan["weeks"]
        if g not in paths or datetime.fromisoformat(load(paths[g])["deadline"]) > clock
    ]


@frozen_sampling()
def cases(plan):
    items = []
    for g, seed in zip(plan["weeks"], plan["seeds"], strict=True):
        items.extend(split(plan["season"], [g], plan["cases_per_week"], 39, seed=seed))
    require(
        len(set(map(prompt, items))) == len(items), "Unexpected duplicate on final test"
    )
    return items


def summarize(items, arms):
    keys = list(map(pair, items))
    stats = {}
    flags = []
    for name, rows in arms.items():
        require(items == [r["case"] for r in rows], "Mismatched cases")
        multi = [r for r in rows if len(r["eligible"]) > 1]
        flags.append([int(bool(r["metric"])) for r in rows])
        stats[name] = dict(
            n=len(rows),
            supported=sum(flags[-1]),
            multiple=len(multi),
            multiple_supported=sum(bool(r["metric"]) for r in multi),
            fallbacks=sum(not r["metric"] for r in multi),
        )
    a, b = flags
    return dict(
        cases=digest(items),
        arms=stats,
        difference=interval(keys, [x - y for x, y in zip(a, b, strict=True)]),
    )


def main(run):
    plan = final_protocol()
    todo = pending(plan, history(plan["season"]), now())
    lock = read(ROOT / "configs/final-lock.json")
    require(
        identity(plan) == lock,
        "The frozen protocol, adapter or generation code changed",
    )
    if todo or not run:
        print("Pending gameweeks", todo) if todo else print(
            "Ready for final comparison"
        )
        return
    verify()
    items = cases(plan)
    path = OUT / "prospective"
    fingerprint = dict(lock=lock, cases=digest(items))
    manifest = path / "inputs.json"
    if manifest.exists():
        require(read(manifest) == fingerprint, "Different prospective inputs")
    else:
        save(manifest, fingerprint)
    arms = {}
    for arm in plan["adapters"]:
        model = MLX(ROOT / "adapters" / arm, max_tokens=24)
        try:
            require(
                model.identity["adapter"] == lock["weights"][arm], "Adapter changed"
            )
            arms[arm] = evaluate(model, items, path / f"{arm}.jsonl")
        finally:
            model.close()
    result = summarize(items, arms)
    save(ROOT / "docs/prospective.json", json.dumps(result, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    main(parser.parse_args().run)
