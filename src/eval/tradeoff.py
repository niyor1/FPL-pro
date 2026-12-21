"""Measure supported comparisons and trade-off coverage separately from fluency."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import monotonic

from src.core import CFG, OUT, digest, encode, require, save
from src.generation.scenarios import cases
from src.inference.models import MLX, Ollama
from src.tracking import experiment
from src.train.checkpoint import verify_adapter
from src.validation.tradeoff import FALLBACK, SCHEMA, eligible, prompt, select


def summarize(rows):
    require(rows, "No comparison cases")
    return dict(
        n=len(rows),
        accepted=sum(bool(r["metric"]) for r in rows),
        opportunities=sum(r["eligible"] != [FALLBACK] for r in rows),
        tradeoffs=sum(r["metric"] not in (None, FALLBACK) for r in rows),
        multiple=sum(len(r["eligible"]) > 1 for r in rows),
        distribution=dict(Counter(r["metric"] or "invalid" for r in rows)),
        cases_hash=digest([r["case"] for r in rows]),
    )


def evaluate(model, items, path, *, teacher=False, reverse=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    settings = dict(
        model=model.identity,
        teacher=teacher,
        schema=SCHEMA if teacher else None,
        seed=CFG["seed"],
        max_tokens=model.max_tokens,
    )
    cached = {}
    if path.exists():
        with path.open("rb+") as file:
            while line := file.readline():
                if not line.endswith(b"\n"):
                    file.truncate(file.tell() - len(line))
                    break
                row = json.loads(line)
                cached[row["key"]] = row
    rows = []
    with (
        experiment("tradeoff", log=str(path), **settings) as run,
        path.open("a") as log,
    ):
        for case in items:
            text = prompt(case, teacher=teacher, reverse=reverse)
            key = digest([settings, case, text])
            row = cached.get(key)
            if row is None:
                start = monotonic()
                answer, stats = model(text)
                row = dict(
                    key=key,
                    settings=settings,
                    case=case,
                    prompt=text,
                    output=answer,
                    stats=stats,
                    seconds=monotonic() - start,
                )
                log.write(encode(row) + "\n")
                log.flush()
            require(
                row["prompt"] == text
                and row["settings"] == settings
                and row["case"] == case,
                "Cache mismatch",
            )
            metric = select(case, row["output"])
            rows.append(row | dict(eligible=list(eligible(case)), metric=metric))
            if len(rows) % 50 == 0:
                print(len(rows), "processed", flush=True)
        summary = summarize(rows)
        run.update(metrics=summary, cached=sum(r["key"] in cached for r in rows))
    save(
        path.with_suffix(".metrics.json"),
        dict(settings=settings, summary=summary, keys=[r["key"] for r in rows]),
    )
    print(summary, flush=True)
    return rows


def teacher_model():
    return Ollama(CFG["teacher"], max_tokens=24)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["pilot", "teacher", "student"])
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--weeks", nargs="+", type=int, default=[14, 15])
    args = parser.parse_args()
    teacher = args.engine != "student"
    require(not (teacher and args.adapter), "Only students use adapters")
    pilot = args.engine == "pilot"
    from src.generation.tradeoff import split

    items = (
        cases(args.season, [6], 24)
        if pilot
        else split(args.season, args.weeks, args.count, 39)
    )
    if args.engine == "teacher":
        items = [c for c in items if len(eligible(c)) > 1]
    label = args.adapter.name if args.adapter else args.engine
    if args.reverse:
        require(args.engine == "teacher", "Only reverse teacher options")
        label += "-reverse"
    if args.adapter and (args.adapter / "source.json").exists():
        verify_adapter(args.adapter)
    model = teacher_model() if teacher else MLX(args.adapter, max_tokens=24)
    try:
        evaluate(
            model,
            items,
            OUT / "tradeoff" / f"{label}.jsonl",
            teacher=teacher,
            reverse=args.reverse,
        )
    finally:
        model.close()
