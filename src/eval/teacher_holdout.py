"""Run a fresh, fixed GW16 comparison after choosing the training policies on GW14–15."""

import json

from src.core import CFG, DATA, OUT, ROOT, digest, read, require, save
from src.eval.teacher_report import compare, pair_ids
from src.eval.tradeoff import evaluate, summarize
from src.generation.tradeoff import split, splits
from src.inference.models import MLX
from src.validation.tradeoff import FALLBACK, FIELDS, eligible, prompt, select

SEED = 9581


def run_model(name, items):
    adapter = ROOT / "adapters" / name if name != "student" else None
    if adapter:
        source = read(adapter / "source.json")
        directory = DATA / "synthetic" / name
        manifest = read(directory / "manifest.json")
        require(
            source
            == dict(
                dataset=manifest,
                student=CFG["student"],
                revision=CFG["revision"],
                iters=100,
            ),
            "Mismatched adapter",
        )
        records = list(
            map(json.loads, (directory / "train.jsonl").read_text().splitlines())
        )
        require(digest(records) == manifest["train_hash"], "Training data changed")
    model = MLX(adapter, max_tokens=24)
    try:
        return evaluate(model, items, OUT / "tradeoff" / "gw16" / f"{name}.jsonl")
    finally:
        model.close()


def audit_balanced(data):
    from src.eval.teacher_report import load_run
    from src.generation.tradeoff import balance_disagreements

    train = data["train"]
    questions = [c for c in train if len(eligible(c)) > 1]
    folder = OUT / "tradeoff"
    a = load_run(folder, "train", questions, True)
    b = load_run(folder, "train-reverse", questions, True, reverse=True)
    require(a[0]["settings"] == b[0]["settings"], "Teacher changed")
    agreed = {
        digest(x["case"]): x["metric"]
        for x, y in zip(a, b, strict=True)
        if x["metric"] and x["metric"] == y["metric"]
    }
    directory = DATA / "synthetic" / "balanced-tradeoff"
    targets = balance_disagreements(train, agreed)
    records = list(
        map(json.loads, (directory / "train.jsonl").read_text().splitlines())
    )
    for case, record, target in zip(train, records, targets, strict=True):
        user, answer = record["messages"]
        require(
            user["content"] == prompt(case)
            and select(case, answer["content"]) == target,
            "Unverified label",
        )
        if digest(case) in agreed:
            require(target == agreed[digest(case)], "Consensus displaced")
    return read(directory / "manifest.json")


def summary(rows):
    details = summarize(rows)
    details["model"] = rows[0]["settings"]["model"]
    categories = {}
    for kind in [*FIELDS, FALLBACK, "multiple"]:
        group = [
            r
            for r in rows
            if (
                r["eligible"] == [kind]
                if kind != "multiple"
                else len(r["eligible"]) > 1
            )
        ]
        categories[kind] = dict(
            n=len(group), passed=sum(bool(r["metric"]) for r in group)
        )
    details["by_task"] = categories
    return details


def run():
    data = splits(2026, 500)
    test = split(2026, [16], 100, 20, seed=SEED)
    prompts = {prompt(c) for c in test}
    previous = {prompt(c) for group in data.values() for c in group}
    require(
        len(prompts) == 100 and not previous.intersection(prompts), "Holdout overlap"
    )
    balanced = audit_balanced(data)
    cases_hash = digest(test)
    results = {}
    rows = {}
    for name in [
        "student",
        "rule-tradeoff",
        "teacher-tradeoff",
        "stable-tradeoff",
        "balanced-tradeoff",
    ]:
        rows[name] = run_model(name, test)
        metrics = summary(rows[name])
        require(metrics["cases_hash"] == cases_hash, "Mismatched holdout")
        if name != "student":
            metrics["versus_base"] = compare(rows[name], rows["student"])
        if name not in ("student", "rule-tradeoff"):
            metrics["versus_rule_adapter"] = compare(rows[name], rows["rule-tradeoff"])
        results[name] = metrics
    report = dict(
        gameweek=16,
        seed=SEED,
        season=2026,
        snapshot=test[0]["snapshot"],
        distinct_ordered_pairs=len({pair_ids(c) for c in test}),
        training=balanced,
        results=results,
    )
    save(ROOT / "docs/teacher-holdout.json", json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    for name, r in run()["results"].items():
        print(name, r["accepted"], r["by_task"]["multiple"])
