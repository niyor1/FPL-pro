"""Recheck saved comparisons, grouping repeated player pairs for uncertainty estimates."""

import json
from collections import Counter, defaultdict

import numpy as np

from src.core import DATA, OUT, ROOT, digest, encode, read, require, save
from src.eval.teacher_report import load_run, pair_ids, recorded_splits
from src.validation.tradeoff import (
    FALLBACK,
    FIELDS,
    checked_choice,
    eligible,
    prompt,
    select,
)

DRAWS = 5000


def pair(case):
    return tuple(sorted(pair_ids(case)))


def players(cases):
    return {pid for c in cases for pid in pair(c)}


def coverage(cases, training=None):
    features = [prompt(c) for c in cases]
    counts = Counter(map(pair, cases))
    result = dict(
        n=len(cases),
        unique_prompts=len(set(features)),
        duplicated_prompts=len(features) - len(set(features)),
        distinct_players=len(players(cases)),
        distinct_unordered_pairs=len(counts),
        largest_pair_count=max(counts.values(), default=0),
        by_week=dict(Counter(c["gw"] for c in cases)),
    )
    if training is not None:
        ids = players(training)
        pairs = set(map(pair, training))
        result.update(
            shared_prompts=len(set(features) & {prompt(c) for c in training}),
            unseen_pair_cases=sum(n for k, n in counts.items() if k not in pairs),
            both_unseen_cases=sum(
                n for k, n in counts.items() if len(k) == 2 and ids.isdisjoint(k)
            ),
            one_unseen_cases=sum(
                n for k, n in counts.items() if len(set(k) - ids) == 1
            ),
        )
    return result


def interval(keys, values, seed=42):
    """Draw whole clusters with replacement. Keep all rows and their original weights."""
    grouped = defaultdict(list)
    for key, value in zip(keys, values, strict=True):
        grouped[key].append(value)
    require(grouped, "Missing observations")
    means = np.array([sum(v) for v in grouped.values()], dtype=float)
    sizes = np.array([len(v) for v in grouped.values()])
    result = dict(
        estimate=round(float(means.sum() / sizes.sum()), 4),
        groups=len(sizes),
        interval95=None,
    )
    if len(sizes) > 1:
        draws = np.random.default_rng(seed).integers(
            len(sizes), size=(DRAWS, len(sizes))
        )
        averages = means[draws].sum(axis=1) / sizes[draws].sum(axis=1)
        result["interval95"] = np.quantile(averages, [0.025, 0.975]).round(4).tolist()
    return result


def logged_cases(folder):
    """Use the specific cached evaluation even if a newer GW16 capture now exists."""
    meta = read(folder / "student.metrics.json")
    cached = {
        r["key"]: r
        for r in map(json.loads, (folder / "student.jsonl").read_text().splitlines())
    }
    return [cached[k]["case"] for k in meta["keys"]]


def replay_choice(case, row):
    """Exercise the actual single-option bypass and blind student checks offline."""

    def cached(text):
        require(text == row["prompt"], "Student prompt changed")
        return row["output"], {}

    decision = checked_choice(case, cached, teacher=False)
    metric = decision["metric"] or eligible(case)[0]
    require(select(case, encode({"metric": metric})) == metric, "Unsupported fallback")
    return decision.get("reason") == "unsupported answer"


def score(folder, reference, items, training):
    keys = [pair(c) for c in items]
    ids = players(training)
    multi = [i for i, c in enumerate(items) if len(eligible(c)) > 1]
    novel = [i for i, k in enumerate(keys) if len(k) == 2 and ids.isdisjoint(k)]
    require(len(set(map(prompt, items))) == len(items), "Repeated test prompt")
    for c in items:
        swapped = c | dict(cards=c["cards"][::-1])
        for teacher in (False, True):
            require(
                prompt(c, teacher=teacher) == prompt(swapped, teacher=teacher),
                "Order-dependent evidence",
            )
    results = {}
    passed = {}
    for name, expected in reference["results"].items():
        require(expected["cases_hash"] == digest(items), "Unpaired cases")
        rows = load_run(folder, name, items, False)
        require(rows[0]["settings"]["model"] == expected["model"], "Different model")
        flags = [int(bool(r["metric"])) for r in rows]
        require(sum(flags) == expected["accepted"], "Published score differs")
        fallback_count = sum(
            replay_choice(c, row) for c, row in zip(items, rows, strict=True)
        )
        require(
            fallback_count == sum(1 - flags[i] for i in multi), "Unexpected fallback"
        )
        passed[name] = flags
        results[name] = dict(
            raw=interval(keys, flags),
            supported=sum(flags),
            both_unseen_supported=sum(flags[i] for i in novel),
            multiple_supported=sum(flags[i] for i in multi),
            rule_fallbacks=fallback_count,
            verified_supported=len(items),
        )
    for name, flags in passed.items():
        differences = [
            v - b for v, b in zip(flags, passed["rule-tradeoff"], strict=True)
        ]
        results[name]["difference_vs_rule_adapter"] = interval(keys, differences)
        results[name]["multiple_difference_vs_rule_adapter"] = (
            interval([keys[i] for i in multi], [differences[i] for i in multi])
            if multi
            else None
        )
        # Give rare pairs the same influence as frequent pairs for a sensitivity check.
        totals = Counter(keys)
        results[name]["equal_pair_difference_vs_rule_adapter"] = round(
            sum(d / totals[k] for k, d in zip(keys, differences, strict=True))
            / len(totals),
            4,
        )
    # The fixed rule has no learned component. It is always eligible by construction.
    verified = sum(
        select(c, encode({"metric": eligible(c)[0]})) is not None for c in items
    )
    return dict(
        coverage=coverage(items, training),
        order_checked=len(items),
        multiple=len(multi),
        python_supported=verified,
        models=results,
    )


def labels(training):
    out = {}
    for name in ("rule", "teacher", "stable", "balanced"):
        folder = DATA / "synthetic" / (name + "-tradeoff")
        records = list(
            map(json.loads, (folder / "train.jsonl").read_text().splitlines())
        )
        manifest = read(folder / "manifest.json")
        require(
            digest(records) == manifest["train_hash"]
            and digest(training) == manifest["split_hashes"]["train"],
            "Unequal training data",
        )
        counts = Counter()
        for c, r in zip(training, records, strict=True):
            user, answer = r["messages"]
            choice = select(c, answer["content"])
            require(
                user["content"] == prompt(c) and choice, "Unverified training label"
            )
            counts[choice] += 1
        out[name] = {k: counts[k] for k in (*FIELDS, FALLBACK)}
    return out


def audit():
    data = recorded_splits(read(DATA / "synthetic/rule-tradeoff/manifest.json"))
    train = data["train"]
    folder = OUT / "tradeoff"
    late = logged_cases(folder / "gw16")
    all_cases = [c for split in [*data.values(), late] for c in split]
    require(
        len(set(map(prompt, all_cases))) == len(all_cases),
        "Duplicate comparison prompt across splits",
    )
    return dict(
        draws=DRAWS,
        seed=42,
        train=coverage(train),
        validation=coverage(data["valid"], train),
        labels=labels(train),
        gw14_15=score(folder, read(ROOT / "docs/teacher.json"), data["test"], train),
        gw16=score(
            folder / "gw16", read(ROOT / "docs/teacher-holdout.json"), late, train
        ),
    )


if __name__ == "__main__":
    report = audit()
    save(OUT / "offline-audit.json", report)
    for name in ("gw14_15", "gw16"):
        result = report[name]
        print(name, result["coverage"], result["models"]["stable-tradeoff"])
