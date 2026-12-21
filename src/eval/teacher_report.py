"""Recheck cached replies and export only paired aggregate evidence."""

import argparse
import json
from hashlib import sha256

from src.core import CFG, DATA, OUT, ROOT, digest, read, require, save
from src.eval.tradeoff import summarize
from src.generation.scenarios import frozen_sampling
from src.generation.tradeoff import splits
from src.train.checkpoint import verify_adapter
from src.validation.explanation import evidence
from src.validation.tradeoff import FALLBACK, FIELDS, eligible, leaders, prompt, select


def load_run(folder, label, items, teacher, reverse=False):
    path = folder / (label + ".jsonl")
    meta = read(path.with_suffix(".metrics.json"))
    settings = meta["settings"]
    require(settings["teacher"] == teacher, "Wrong prompt type")
    cached = {r["key"]: r for r in map(json.loads, path.read_text().splitlines())}
    rows = []
    for case in items:
        text = prompt(case, teacher=teacher, reverse=reverse)
        key = digest([settings, case, text])
        require(key in cached, "Missing paired response")
        row = cached[key]
        require(
            row["case"] == case
            and row["prompt"] == text
            and row["settings"] == settings,
            "Different inputs",
        )
        rows.append(
            row
            | dict(eligible=list(eligible(case)), metric=select(case, row["output"]))
        )
    require(meta["keys"] == [r["key"] for r in rows], "Different experiment order")
    require(summarize(rows) == meta["summary"], "Summary differs from raw log")
    return rows


def compare(rows, reference):
    require(
        [r["case"] for r in rows] == [r["case"] for r in reference],
        "Different test cases",
    )
    return dict(
        improved=sum(
            bool(a["metric"]) and not b["metric"]
            for a, b in zip(rows, reference, strict=True)
        ),
        regressed=sum(
            not a["metric"] and bool(b["metric"])
            for a, b in zip(rows, reference, strict=True)
        ),
        changed=sum(
            a["metric"] != b["metric"] for a, b in zip(rows, reference, strict=True)
        ),
    )


def preference(rows, teacher):
    shared = [
        (r["metric"], teacher[digest(r["case"])])
        for r in rows
        if digest(r["case"]) in teacher
    ]
    return dict(n=len(shared), agreed=sum(a == b for a, b in shared))


def pilot_result(folder):
    from src.generation.scenarios import cases

    new = load_run(folder, "pilot", list(cases(2026, [6], 24)), True)
    report = summarize(new)
    original = OUT / "teacher-explain-train.jsonl"
    if original.exists():
        cache = {}
        for row in map(json.loads, original.read_text().splitlines()):
            if row["identity"].get("digest") == new[0]["settings"]["model"]["digest"]:
                cache[digest(row["case"])] = row
        if all(digest(r["case"]) in cache for r in new):
            report["legacy_tradeoffs"] = sum(
                json.loads(cache[digest(r["case"])]["output"])["reason"]
                in evidence(r["case"])[3:]
                for r in new
            )
    return report


def pair_ids(case):
    return tuple(row["id"] for row in leaders(case) if row)


def recorded_splits(train_meta):
    """Rebuild only the exact splits identified by a saved training manifest."""
    args = train_meta["season"], train_meta["requested"]
    data = splits(*args)
    if train_meta["split_hashes"] != {k: digest(v) for k, v in data.items()}:
        with frozen_sampling():
            data = splits(*args)
    require(
        train_meta["split_hashes"] == {k: digest(v) for k, v in data.items()},
        "Different splits",
    )
    return data


def report(*, stable=False):
    folder = OUT / "tradeoff"
    dataset = DATA / "synthetic"
    train_meta = read(dataset / "teacher-tradeoff/manifest.json")
    data = recorded_splits(train_meta)
    training_pairs = {pair_ids(c) for c in data["train"]}
    requests = [c for c in data["train"] if len(eligible(c)) > 1]
    training = load_run(folder, "train", requests, True)
    test = data["test"]
    heldout = load_run(
        folder, "teacher", [c for c in test if len(eligible(c)) > 1], True
    )
    reversed_rows = load_run(
        folder, "teacher-reverse", [r["case"] for r in heldout], True, reverse=True
    )
    require(
        heldout[0]["settings"]
        == training[0]["settings"]
        == reversed_rows[0]["settings"],
        "Different teacher",
    )
    consistent = {
        digest(r["case"]): r["metric"]
        for r, b in zip(heldout, reversed_rows, strict=True)
        if r["metric"] and r["metric"] == b["metric"]
    }
    teacher = {digest(row["case"]): row["metric"] for row in heldout if row["metric"]}
    labels = {digest(row["case"]): row["metric"] for row in training if row["metric"]}
    runs = {}
    results = {}
    arms = ["student", "rule-tradeoff", "teacher-tradeoff"]
    stable_meta = None
    if stable:
        arms.append("stable-tradeoff")
        stable_meta = read(dataset / "stable-tradeoff/manifest.json")
        reverse = load_run(folder, "train-reverse", requests, True, reverse=True)
        require(
            reverse[0]["settings"] == training[0]["settings"],
            "Different training teacher",
        )
        stable_labels = {
            digest(r["case"]): r["metric"]
            for r in reverse
            if r["metric"] and r["metric"] == labels.get(digest(r["case"]))
        }
        require(
            len(stable_labels) == stable_meta["verified_teacher_labels"],
            "Wrong number of stable labels",
        )
    for name in arms:
        rows = load_run(folder, name, test, False)
        runs[name] = rows
        identity = rows[0]["settings"]["model"]
        require(
            rows[0]["settings"]["max_tokens"] == 24
            and identity["revision"]
            == runs["student"][0]["settings"]["model"]["revision"],
            "Different student settings",
        )
        result = dict(
            model=identity,
            **summarize(rows),
            teacher_agreement=preference(rows, teacher),
            stable_teacher_agreement=preference(rows, consistent),
        )
        result["fallback_count"] = result["n"] - result["accepted"]
        unseen = [r for r in rows if pair_ids(r["case"]) not in training_pairs]
        result["unseen_ordered_pair"] = dict(
            n=len(unseen),
            pairs=len({pair_ids(r["case"]) for r in unseen}),
            passed=sum(bool(r["metric"]) for r in unseen),
        )
        result["live_rule_fallbacks"] = sum(
            len(r["eligible"]) > 1 and not r["metric"] for r in rows
        )
        result["raw_accuracy_by_task"] = {}
        for task in ["projection", "one_advantage", "several_advantages"]:
            subset = [
                r
                for r in rows
                if (
                    "projection"
                    if r["eligible"] == [FALLBACK]
                    else "one_advantage"
                    if len(r["eligible"]) == 1
                    else "several_advantages"
                )
                == task
            ]
            result["raw_accuracy_by_task"][task] = dict(
                n=len(subset), passed=sum(bool(r["metric"]) for r in subset)
            )
        result["only_supported_metric"] = {}
        for metric in (*FIELDS, FALLBACK):
            forced = [r for r in rows if r["eligible"] == [metric]]
            result["only_supported_metric"][metric] = dict(
                n=len(forced), passed=sum(r["metric"] == metric for r in forced)
            )
        if name != "student":
            adapter = ROOT / "adapters" / name
            manifest = read(dataset / name / "manifest.json")
            verify_adapter(adapter, dataset=manifest, iters=100, seed=CFG["seed"])
            require(
                sha256((adapter / "adapters.safetensors").read_bytes()).hexdigest()
                == identity["adapter"],
                "Adapter changed",
            )
            records = list(
                map(
                    json.loads,
                    (dataset / name / "train.jsonl").read_text().splitlines(),
                )
            )
            require(digest(records) == manifest["train_hash"], "Training hash changed")
            for record, case in zip(records, data["train"], strict=True):
                user, answer = record["messages"]
                target = eligible(case)[0]
                if name == "teacher-tradeoff":
                    target = labels.get(digest(case), target)
                elif name == "stable-tradeoff":
                    target = stable_labels.get(digest(case), target)
                require(
                    user["content"] == prompt(case)
                    and select(case, answer["content"]) == target,
                    "Mismatched supervision",
                )
            result["versus_base"] = compare(rows, runs["student"])
            if name != "rule-tradeoff":
                result["versus_rule_adapter"] = compare(rows, runs["rule-tradeoff"])
            if name == "stable-tradeoff":
                result["versus_single_pass"] = compare(rows, runs["teacher-tradeoff"])
        results[name] = result
    return dict(
        pilot=pilot_result(folder),
        distinct_player_pairs={
            key: len({pair_ids(c) for c in values}) for key, values in data.items()
        },
        training=train_meta,
        stable_training=stable_meta,
        training_calls=summarize(training),
        heldout_teacher=summarize(heldout),
        order_check=dict(
            n=len(heldout),
            same_supported=len(consistent),
            reverse_accepted=summarize(reversed_rows)["accepted"],
        ),
        fixed_rule_agreement=preference(
            [dict(case=c, metric=eligible(c)[0]) for c in test], teacher
        ),
        updates_per_adapter=100,
        results=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stable", action="store_true")
    metrics = report(stable=parser.parse_args().stable)
    save(ROOT / "docs/teacher.json", json.dumps(metrics, indent=2) + "\n")
    for name, r in metrics["results"].items():
        print(name, r["accepted"], r["tradeoffs"], r["teacher_agreement"])
