"""Run reproducible, resumable comparisons. Logs include every failure."""

import argparse
import json
import time
from pathlib import Path

from src.core import OUT, digest, encode, require, save
from src.generation.scenarios import cases
from src.inference.factory import engine
from src.tracking import experiment
from src.validation.claims import assess, prompt, summary
from src.validation.explanation import reference


def evaluate(model, items, mode, path):
    identity = model.identity if model else {"model": "template"}
    with experiment("evaluate", model=identity, mode=mode, log=str(path)) as run:
        return _evaluate(model, items, mode, path, run, identity)


def _evaluate(model, items, mode, path, run, identity):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    old = {}
    if path.exists():
        with path.open("rb+") as f:
            while line := f.readline():
                if not line.endswith(b"\n"):
                    f.truncate(f.tell() - len(line))
                    break
                record = json.loads(line)
                old[record["key"]] = record
    rows = []
    with path.open("a") as f:
        for c in items:
            text = prompt(c, mode)

            key = digest([identity, c, text])
            if key in old:
                row = old[key]
                row["metrics"] = assess(c, row["output"], mode)
            else:
                start = time.monotonic()
                raw, details = (
                    model(text)
                    if model
                    else (encode(reference(c) if mode == "explain" else c["best"]), {})
                )
                row = dict(
                    key=key,
                    identity=identity,
                    case=c,
                    mode=mode,
                    prompt=text,
                    output=raw,
                    details=details,
                    seconds=time.monotonic() - start,
                    metrics=assess(c, raw, mode),
                )
                f.write(encode(row) + "\n")
                f.flush()
            rows.append(row)
            if len(rows) % 10 == 0:
                print(len(rows), summary(rows), flush=True)
    require(rows, "No evaluation inputs")
    run.update(
        input_hash=digest([row["case"] for row in rows]),
        cached=sum(row["key"] in old for row in rows),
        metrics=summary(rows),
    )
    report = dict(
        identity=identity,
        mode=mode,
        metrics=summary(rows),
        keys=[r["key"] for r in rows],
    )
    save(path.with_suffix(".summary.json"), report)
    print(report["metrics"], flush=True)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("model", choices=["template", "mlx", "teacher", "ollama", "raw"])
    p.add_argument("--adapter", type=Path)
    p.add_argument(
        "--mode",
        choices=["context", "blind", "fixed", "calculate", "explain"],
        default="context",
    )
    p.add_argument("--count", type=int, default=20)
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--weeks", nargs="+", type=int, default=[14, 15])
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    require(not a.adapter or a.model == "mlx", "Adapters require MLX")
    model = engine(a.model, a.adapter)
    label = a.model + ("-tuned" if a.adapter else "") + "-" + a.mode
    try:
        evaluate(
            model,
            cases(a.season, a.weeks, a.count),
            a.mode,
            a.output or OUT / (label + ".jsonl"),
        )
    finally:
        if model:
            model.close()


if __name__ == "__main__":
    main()
