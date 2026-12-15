"""Matched training arms for learning when a runner-up has a concrete advantage."""

import argparse
from collections import Counter
from pathlib import Path

from src.core import CFG, DATA, OUT, digest, encode, read, require, save
from src.eval.tradeoff import evaluate, teacher_model
from src.generation.run import pair, write_split
from src.generation.scenarios import cases
from src.validation.tradeoff import eligible, prompt, select


def split(season, weeks, count, before, seed=CFG["seed"]):
    """Keep distinct student inputs in non-overlapping forecast windows."""
    seen = set()
    items = []
    for case in cases(season, weeks, max(200, count * 12), seed=seed):
        if case["gw"] + case["horizon"] > before:
            continue
        text = prompt(case)
        if text in seen:
            continue
        seen.add(text)
        items.append(case)
        if len(items) == count:
            return items
    raise ValueError("Not enough unique comparisons for this split")


def splits(season, count):
    require(0 < count, "Request at least one example")
    data = dict(
        train=split(season, [6, 7, 8, 9], count, 10),
        valid=split(season, [10], 50, 14),
        test=split(season, [14, 15], 100, 19),
    )
    texts = [prompt(c) for group in data.values() for c in group]
    require(len(set(texts)) == len(texts), "Comparison duplicated between splits")
    return data


def label(case, metric):
    answer = encode(dict(metric=metric))
    require(select(case, answer) is not None, "Invalid training target")
    return pair(prompt(case), answer)


def balance_disagreements(train, agreed):
    """Keep consensus and unique facts. Use only training counts to break disputed choices."""
    targets = []
    pending = []
    for i, c in enumerate(train):
        options = eligible(c)
        chosen = options[0] if len(options) == 1 else agreed.get(digest(c))
        targets.append(chosen)
        if chosen is None:
            pending.append((i, options))
    counts = Counter(t for t in targets if t)
    # Resolve the least flexible cases first. Fixed field order breaks ties.
    for i, options in sorted(pending, key=lambda entry: len(entry[1])):
        metric = min(options, key=lambda k: counts[k])
        targets[i] = metric
        counts[metric] += 1
    return targets


def build(season, count, root, log, *, single_pass=False):
    data = splits(season, count)
    train = data["train"]
    ambiguous = [c for c in train if len(eligible(c)) > 1]
    teacher = teacher_model() if ambiguous else None
    try:
        rows = evaluate(teacher, ambiguous, log, teacher=True) if ambiguous else []
        reverse = []
        if not single_pass and rows:
            reverse = evaluate(
                teacher,
                ambiguous,
                log.with_name(log.stem + "-reverse.jsonl"),
                teacher=True,
                reverse=True,
            )
    finally:
        if teacher:
            teacher.close()
    decisions = {digest(r["case"]): r["metric"] for r in rows if r["metric"]}
    if not single_pass:
        decisions = {
            digest(r["case"]): r["metric"]
            for r in reverse
            if r["metric"] and r["metric"] == decisions.get(digest(r["case"]))
        }
    default = [eligible(c)[0] for c in train]
    # Rejected answers never enter training. Record every use of the rule fallback.
    learned = [
        decisions.get(digest(c), base) for c, base in zip(train, default, strict=True)
    ]
    common = dict(
        mode="tradeoff",
        season=season,
        seed=CFG["seed"],
        requested=count,
        accepted=len(train),
        train_weeks=sorted({c["gw"] for c in train}),
        valid_weeks=[10],
        test_weeks=[14, 15],
        split_hashes={name: digest(items) for name, items in data.items()},
    )
    arm = "teacher" if single_pass else "stable"
    variants = [("rule", default), (arm, learned)]
    if not single_pass:
        variants.append(("balanced", balance_disagreements(train, decisions)))
    for method, targets in variants:
        dest = root / f"{method}-tradeoff"
        output = {
            name: [label(c, eligible(c)[0]) for c in values]
            for name, values in data.items()
            if name != "train"
        }
        output["train"] = [label(c, m) for c, m in zip(train, targets, strict=True)]
        manifest = dict(
            **common,
            source=teacher.identity
            if method != "rule" and teacher
            else {"model": "rule"},
            distribution=dict(Counter(targets)),
            train_hash=digest(output["train"]),
            teacher_requests=len(rows) + len(reverse) if method != "rule" else 0,
            verified_teacher_labels=len(decisions) if method != "rule" else 0,
            differences_from_rule=sum(
                a != b for a, b in zip(default, targets, strict=True)
            ),
        )
        if method in ("stable", "balanced"):
            manifest.update(
                agreement_required=True,
                rule_fallbacks=len(rows) - len(decisions),
                single_option=count - len(rows),
            )
        if method == "balanced":
            manifest.update(
                fallback="least represented supported metric",
                differences_from_stable=sum(
                    a != b for a, b in zip(learned, targets, strict=True)
                ),
            )
        if (dest / "manifest.json").exists():
            require(
                read(dest / "manifest.json") == manifest,
                "Dataset differs. Choose a separate --root.",
            )
        for name, records in output.items():
            write_split(dest, name, records)
        save(dest / "manifest.json", manifest)
        print(
            method,
            manifest["distribution"],
            manifest["differences_from_rule"],
            "different from rule",
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--season", type=int, default=2026)
    parser.add_argument("--root", type=Path, default=DATA / "synthetic")
    parser.add_argument(
        "--single-pass",
        action="store_true",
        help="Reproduce the one-order teacher experiment",
    )
    args = parser.parse_args()
    build(
        args.season,
        args.count,
        args.root,
        OUT / "tradeoff" / "train.jsonl",
        single_pass=args.single_pass,
    )
