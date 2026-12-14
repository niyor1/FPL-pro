"""Build a portable results file without copying squads, prompts or model weights."""

import json

from src.core import OUT, ROOT, digest, read, require, save
from src.validation.claims import assess, summary

PAIRS = [
    ("mlx-context", "mlx-tuned-context"),
    ("mlx-calculate", "mlx-tuned-calculate"),
    ("mlx-explain", "mlx-tuned-explain"),
    ("calculation-base", "calculation-adapter"),
    ("stress-base", "stress-adapter"),
]


def load_run(path):
    meta = read(path)
    log = path.with_name(path.name.replace(".summary.json", ".jsonl"))
    keys = set(meta["keys"])
    rows = {}
    with log.open() as stream:
        for line in stream:
            row = json.loads(line)
            if row["key"] not in keys:
                continue
            require(row["identity"] == meta["identity"], "Model identity mismatch")
            require(
                row["key"] == digest([row["identity"], row["case"], row["prompt"]]),
                "Experiment input changed",
            )
            row["metrics"] = assess(row["case"], row["output"], row["mode"])
            rows[row["key"]] = row
    require(len(rows) == len(meta["keys"]), "Incomplete run")
    data = [rows[k] for k in meta["keys"]]
    results = summary(data)
    results["passed"] = sum(r["metrics"]["success"] for r in data)
    results["cited"] = sum(r["metrics"]["cited"] for r in data)
    results["incorrect"] = results["cited"] - sum(r["metrics"]["correct"] for r in data)
    results["gameweeks"] = sorted({r["case"]["gw"] for r in data})
    results["snapshots"] = sorted({r["case"]["snapshot"] for r in data})
    results["identity"] = meta["identity"]
    return results, [
        (digest([r["case"], r["prompt"]]), r["metrics"]["success"]) for r in data
    ]


def build():
    metrics, answers, paired = {}, {}, {}
    for path in sorted(OUT.glob("*.summary.json")):
        label = path.name.removesuffix(".summary.json")
        metrics[label], answers[label] = load_run(path)
    for base, adapter in PAIRS:
        if base not in answers or adapter not in answers:
            continue
        before, after = answers[base], answers[adapter]
        require([a for a, _ in before] == [b for b, _ in after], "Unpaired experiment")
        paired[adapter] = dict(
            base=base,
            improved=sum(not x and y for (_, x), (_, y) in zip(before, after)),
            regressed=sum(x and not y for (_, x), (_, y) in zip(before, after)),
        )
    replays = {p.stem: read(p)["summary"] for p in sorted(OUT.glob("replay-*.json"))}
    full = {
        p.stem: {k: v for k, v in read(p).items() if k != "output"}
        for p in sorted(OUT.glob("full-*.json"))
    }
    stress = {
        p.name.split(".")[0]: read(p)
        for p in sorted(OUT.glob("stress-*.breakdown.json"))
    }
    return dict(
        evaluations=metrics,
        paired=paired,
        replays=replays,
        full_prompt=full,
        stress=stress,
    )


if __name__ == "__main__":
    results = build()
    require(results["evaluations"], "No evaluations found")
    save(ROOT / "docs/metrics.json", json.dumps(results, indent=2) + "\n")
    print(results["paired"])
