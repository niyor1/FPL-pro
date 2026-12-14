"""Time the working full-table prompt. Score explicit fields independently of prose."""

import argparse
import re

from benchmarks.bench import ask
from src.core import CFG, OUT, ROOT, digest, index, read, save
from src.inference.models import Ollama
from src.optimiser.rules import check_move, rank


def score(text, case):
    players = index(case["players"])
    rows, _ = rank(
        players,
        case["squad"],
        case["out"],
        {k: p["total_points"] for k, p in players.items()},
    )
    fields = {}
    for key in ["OUT", "IN", "BANK_AFTER"]:
        matches = re.findall(rf"^{key}:\s*(-?\d+)\s*$", text, re.M)
        if len(matches) != 1:
            return dict(parsed=False)
        fields[key] = int(matches[0])
    try:
        bank, _ = check_move(players, case["squad"], [fields["OUT"]], [fields["IN"]])
        feasible = fields["OUT"] == case["out"]
    except ValueError:
        bank = None
        feasible = False
    return dict(
        parsed=True,
        fields=fields,
        feasible=feasible,
        bank_correct=feasible and bank == fields["BANK_AFTER"],
        rank_correct=feasible and fields["IN"] == rows[0]["id"],
    )


def run(role, reuse=False):
    text = (ROOT / "benchmarks/prompt.txt").read_text()
    model = Ollama(CFG[role], schema=False)
    destination = OUT / f"full-{role}.json"
    if reuse and destination.exists():
        previous = read(destination)
        if (
            previous["prompt_hash"] == digest(text)
            and previous["identity"] == model.identity
        ):
            previous["metrics"] = score(
                previous["output"], read(ROOT / "examples/benchmark.json")
            )
            save(destination, previous)
            print(role, "cached", previous["metrics"])
            return
    try:
        answer = ask(model.name, text)
        if "error" in answer:
            raise ValueError(answer["error"])
        content = answer["message"]["content"]
        result = dict(
            identity=model.identity,
            prompt_hash=digest(text),
            output=content,
            metrics=score(content, read(ROOT / "examples/benchmark.json")),
            tokens_per_second=round(
                1e9 * answer["eval_count"] / answer["eval_duration"], 2
            ),
            prompt_tokens=answer["prompt_eval_count"],
            finish=answer["done_reason"],
        )
        save(OUT / f"full-{role}.json", result)
        print(role, result["metrics"], result["tokens_per_second"], flush=True)
    finally:
        model.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=["teacher", "baseline"])
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    run(args.role, args.reuse)
