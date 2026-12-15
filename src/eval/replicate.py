"""Evaluate existing or replicated 4B adapters on the frozen unseen-player sample."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from random import Random
from statistics import mean

from src.core import CFG, DATA, OUT, ROOT, digest, index, read, require, save
from src.eval.offline import interval, replay_choice
from src.eval.teacher_report import load_run
from src.eval.tradeoff import evaluate, summarize
from src.inference.models import MLX
from src.ingest.run import load
from src.optimiser.rules import check_move
from src.tracking import connection
from src.validation.tradeoff import eligible, prompt, render

ARMS = ("rule-tradeoff", "stable-tradeoff")


def prepared():
    ref = read(ROOT / "docs/offline-evaluation.json")["reserve"]
    path = OUT / "reserved" / ref["sha256"] / "cases.jsonl"
    records = list(map(json.loads, path.read_text().splitlines()))
    items = [r["case"] for r in records]
    require(
        digest(records) == ref["sha256"]
        and digest([prompt(c) for c in items]) == ref["prompt_hash"],
        "Reserved inputs changed",
    )
    s = next(
        (
            snap
            for p in sorted((DATA / "processed/2026").glob("gw16-*.json"))
            if (snap := load(p))["raw_sha256"] == ref["snapshot"]
        ),
        None,
    )
    require(s, "Missing original GW16 snapshot")
    pool = index(s["players"])
    for c in items:
        for card in c["cards"]:
            bank, hit = check_move(pool, c["squad"], [c["out"]], [card["id"]])
            require(
                bank == card["bank"] and hit == c["hit"],
                "Illegal comparison or arithmetic",
            )
    return items, [r["seed"] for r in records]


def run(items, arm, seed, cached):
    name = arm if seed == 42 else f"{arm}-seed{seed}"
    adapter = ROOT / "adapters" / name
    meta = read(adapter / "source.json")
    require(
        meta["dataset"] == read(DATA / "synthetic" / arm / "manifest.json")
        and meta["iters"] == 100
        and meta.get("training_seed", 42) == seed
        and read(adapter / "adapter_config.json")["seed"] == seed
        and (adapter / "0000100_adapters.safetensors").read_bytes()
        == (adapter / "adapters.safetensors").read_bytes()
        and meta["revision"] == CFG["revision"],
        "Training mismatch",
    )
    folder = OUT / "reserved-runs"
    if cached:
        rows = load_run(folder, name, items, False)
    else:
        model = MLX(adapter, max_tokens=24)
        try:
            rows = evaluate(model, items, folder / f"{name}.jsonl")
        finally:
            model.close()
    require(
        rows[0]["settings"]["model"]["adapter"]
        == sha256((adapter / "adapters.safetensors").read_bytes()).hexdigest(),
        "Different adapter",
    )
    return rows


def metric(row):
    return row["metric"] or eligible(row["case"])[0]


def report(items, seeds, arms):
    results = {}
    for arm, rows in arms.items():
        require([r["case"] for r in rows] == items, "Unexpected case order")
        multi = [r for r in rows if len(r["eligible"]) > 1]
        fallbacks = sum(replay_choice(c, r) for c, r in zip(items, rows, strict=True))
        results[arm] = summarize(rows) | dict(
            weights=rows[0]["settings"]["model"]["adapter"],
            unsupported=sum(not r["metric"] for r in rows),
            multiple_supported=sum(bool(r["metric"]) for r in multi),
            fallback=fallbacks,
            checked_supported=len(rows),
            by_scenario_seed={
                s: sum(
                    bool(r["metric"])
                    for r, k in zip(rows, seeds, strict=True)
                    if k == s
                )
                for s in sorted(set(seeds))
            },
            seconds=round(sum(r["seconds"] for r in rows), 2),
            tokens=sum(r["stats"]["eval_count"] for r in rows),
        )
    a, b = (arms[k] for k in ARMS)
    diff = [
        int(bool(y["metric"])) - int(bool(x["metric"]))
        for x, y in zip(a, b, strict=True)
    ]
    return dict(
        results=results,
        paired=interval(range(len(items)), diff),
        changed_after_checks=sum(
            metric(x) != metric(y) for x, y in zip(a, b, strict=True)
        ),
    )


def review(items, arms):
    rng = Random(47)
    rows = []
    key = {}
    for i, c in enumerate(items):
        if len(eligible(c)) < 2:
            continue
        answers = {
            "python": eligible(c)[0],
            **{name: metric(replies[i]) for name, replies in arms.items()},
        }
        options = sorted(set(answers.values()))
        if len(options) < 2:
            continue
        rng.shuffle(options)
        code = digest(c)[:12]
        key[code] = {arm: options.index(m) + 1 for arm, m in answers.items()}
        rows.append(
            dict(
                id=code,
                evidence=json.loads(prompt(c).splitlines()[-1]),
                options=[render(c, m) for m in options],
                preferred=None,
            )
        )
    rng.shuffle(rows)
    folder = OUT / "reserved-runs"
    save(folder / "review-key.json", key)
    path = folder / "review-template.json"
    save(path, json.dumps(rows, indent=2) + "\n")
    return len(rows)


def training_cost(arm, seed):
    name = arm if seed == 42 else f"{arm}-seed{seed}"
    with connection() as db:
        for row in db.execute(
            "SELECT metadata,seconds,peak_mib FROM runs WHERE kind='train' AND state='complete' ORDER BY id DESC"
        ):
            info = json.loads(row["metadata"])
            settings = info["settings"]
            if (
                Path(settings["adapter"]).name == name
                and info["seed"] == seed
                and settings["iters"] == 100
                and settings["dataset"]
                == read(ROOT / "adapters" / name / "source.json")["dataset"]
            ):
                return dict(seconds=row["seconds"], peak_rss_mib=row["peak_mib"])
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42])
    parser.add_argument("--cached", action="store_true")
    args = parser.parse_args()
    require(len(set(args.seeds)) == len(args.seeds), "Duplicate training seed")
    items, seeds = prepared()
    out = dict(legal_options=sum(len(c["cards"]) for c in items), runs={})
    for seed in args.seeds:
        arms = {arm: run(items, arm, seed, args.cached) for arm in ARMS}
        out["runs"][seed] = report(items, seeds, arms)
        for arm in ARMS:
            out["runs"][seed]["results"][arm]["training"] = training_cost(arm, seed)
        if seed == 42:
            out["blind_review_cases"] = review(items, arms)
    out["mean_difference"] = round(
        mean(r["paired"]["estimate"] for r in out["runs"].values()), 4
    )
    path = (
        ROOT / "docs/replication.json"
        if args.seeds == [42, 73, 109]
        else OUT / "replication-subset.json"
    )
    save(path, json.dumps(out, indent=2) + "\n")
    print(out["mean_difference"])


if __name__ == "__main__":
    main()
