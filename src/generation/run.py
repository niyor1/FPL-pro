"""Produce checked distillation examples, with resumable candidate logs."""

import argparse
import json

from src.core import CFG, DATA, OUT, digest, encode, require, save
from src.eval.run import evaluate
from src.generation.scenarios import cases
from src.inference.factory import engine
from src.validation.claims import assess, prompt
from src.validation.explanation import reference


def pair(text, raw):
    return dict(
        messages=[dict(role="user", content=text), dict(role="assistant", content=raw)]
    )


def write_split(directory, name, records):
    require(records, f"No passing {name} rows")
    save(directory / (name + ".jsonl"), "".join(encode(r) + "\n" for r in records))


def build(count, season, method, mode, directory):
    # With horizon <=4, GW6 labels end at 9, GW10 at 13, test starts at 14.
    model = engine(method)
    try:
        rows = evaluate(
            model, cases(season, [6], count), mode, OUT / f"{method}-{mode}-train.jsonl"
        )
    finally:
        if model:
            model.close()
    train = []
    for r in rows:
        if assess(r["case"], r["output"], mode)["success"]:
            parsed = json.loads(r["output"])
            train.append(
                pair(
                    r["prompt"],
                    encode(
                        {
                            k: parsed[k]
                            for k in (
                                reference(r["case"])
                                if mode == "explain"
                                else r["case"]["best"]
                            )
                        }
                    ),
                )
            )
    write_split(directory, "train", train)
    for name, weeks in [("valid", [10]), ("test", [14, 15])]:
        records = [
            pair(
                prompt(c, mode),
                encode(reference(c) if mode == "explain" else c["best"]),
            )
            for c in cases(season, weeks, 20)
        ]
        write_split(directory, name, records)
    save(
        directory / "manifest.json",
        dict(
            source=rows[0]["identity"],
            mode=mode,
            season=season,
            train_weeks=[6],
            valid_weeks=[10],
            test_weeks=[14, 15],
            requested=count,
            accepted=len(train),
            seed=CFG["seed"],
            train_hash=digest(train),
        ),
    )
    print("Accepted", len(train), "of", count, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--count", type=int, default=20)
    p.add_argument("--season", type=int, default=2026)
    p.add_argument("--method", choices=["teacher", "template"], default="teacher")
    p.add_argument(
        "--mode",
        choices=["context", "fixed", "calculate", "explain"],
        default="context",
    )
    a = p.parse_args()
    build(
        a.count, a.season, a.method, a.mode, DATA / "synthetic" / f"{a.method}-{a.mode}"
    )
