"""Audit the six raw logs and export compact aggregate results without model weights."""

import json
import re

from src.core import OUT, ROOT, digest, read, require, save
from src.eval.challenge import cases, manifest, prompt
from src.eval.scale import MODELS, sample


def wrapped_value(text):
    """Diagnostic only. Accept a one-field JSON object or a standalone first line."""
    text = text.strip()
    body = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    if body:
        text = body[1]
    try:
        obj = json.loads(text)
    except ValueError:
        obj = None
    if isinstance(obj, dict) and len(obj) == 1:
        value = next(iter(obj.values()))
        if type(value) in (int, str):
            return str(value)
    return text.partition("\n")[0].strip()


def audit_models(rows, percent=10):
    subset = sample(rows, percent)
    prompts = [prompt(r) for r in subset]
    results = {}
    for size, name in MODELS.items():
        item = read(OUT / f"scale-{size}-{percent}.json")
        require(
            item["inputs"] == digest(subset) and item["model"]["model"] == name,
            "Different model or sample",
        )
        key = digest([item["model"], prompts])
        log = OUT / f"scale-{size}-{key[:12]}.jsonl"
        outputs = [json.loads(line) for line in log.read_text().splitlines()]
        require([r["prompt"] for r in outputs] == prompts, "Different prompts")
        replies = [r["output"].strip() for r in outputs]
        labels = [r["answer"] for r in subset]
        require(
            sum(x == y for x, y in zip(replies, labels, strict=True)) == item["passed"],
            "Score mismatch",
        )
        item["valid_format"] = sum(
            bool(re.fullmatch(r"[0-9]+|UNKNOWN|AMBIGUOUS", r)) for r in replies
        )
        item["diagnostic_match"] = sum(
            wrapped_value(x) == y for x, y in zip(replies, labels, strict=True)
        )
        item["log_sha256"] = digest(outputs)
        results[size] = item
    return results


def aggregate(season=2026):
    rows = cases()
    metrics = dict(season=season, challenge=manifest(rows), models=audit_models(rows))
    for kind in ("risk", "minutes"):
        metrics[kind] = read(OUT / f"{kind}-{season}.json")["summary"]
    for horizon in (1, 4):
        replay = read(OUT / f"replay-{season}-{horizon}.json")
        metrics[f"replay_{horizon}"] = dict(
            summary=replay["summary"],
            folds=[
                dict(gw=r["gw"], train=r["train"], snapshot=r["snapshot"])
                for r in replay["folds"]
            ],
        )
    for kind in ("league-replay", "tournament"):
        record = read(OUT / f"{kind}-{season}.json")
        metrics[kind] = {k: v for k, v in record.items() if k != "decisions"}
    reasoning = read(OUT / f"reasoning-{season}.json")
    metrics["reasoning"] = {k: v for k, v in reasoning.items() if k != "rows"}
    return metrics


if __name__ == "__main__":
    metrics = aggregate()
    save(
        ROOT / "docs/improvements.json",
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
    )
    for size, r in metrics["models"].items():
        print(
            size,
            r["passed"],
            r["valid_format"],
            r["diagnostic_match"],
            r["responses_per_second"],
            r["peak_mlx_mib"],
        )
