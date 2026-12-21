"""Make evaluation-only comparisons using new player IDs. Never invoke a model."""

from collections import Counter
from random import Random

from src.core import DATA, OUT, ROOT, digest, encode, index, read, require, save
from src.eval.offline import logged_cases, players
from src.eval.teacher_report import recorded_splits
from src.forecast.model import scores
from src.generation.scenarios import sample, scenario
from src.ingest.run import load
from src.optimiser.rules import rank
from src.validation.tradeoff import eligible, prompt

SEEDS = (811, 1601, 2683, 3761, 4813)
# Across the five batches reserve 3 GK, 34 DEF, 54 MID and 9 FWD comparisons.
POSITIONS = ((1, 7, 10, 2), (1, 7, 10, 2), (1, 6, 11, 2), (0, 7, 11, 2), (0, 7, 12, 1))


def build(snapshot, excluded):
    pool = index(snapshot["players"])
    forecast = {h: scores(snapshot, h) for h in range(1, 5)}
    used = set(excluded)
    rows = []
    for seed, counts in zip(SEEDS, POSITIONS, strict=True):
        rng = Random(seed)
        slots = [p for p, n in enumerate(counts, 1) for _ in range(n)]
        rng.shuffle(slots)
        for position in slots:
            horizon = rng.choice(list(forecast))
            score = forecast[horizon]
            for _ in range(100):
                squad, out = sample(pool, rng, position)
                options, _ = rank(pool, squad, out, score)
                possible = [
                    r["id"]
                    for r in options
                    if r["id"] not in used and pool[r["id"]]["minutes"] > 0
                ]
                if len(possible) < 2:
                    continue
                # Compare a random pair of legal alternatives, not the two league leaders.
                ids = rng.sample(possible, 2)
                scope = [p["id"] for p in squad["picks"]] + ids
                case = scenario(
                    snapshot,
                    {i: pool[i] for i in scope},
                    squad,
                    out,
                    score,
                    horizon,
                    rng,
                )
                require(
                    case and len(case["cards"]) == 2, "Expected two legal alternatives"
                )
                used.update(ids)
                rows.append(dict(seed=seed, case=case))
                break
            else:
                raise ValueError(
                    f"Insufficient disjoint options for position {position}"
                )
    return rows


def verify(rows, excluded):
    seen = set(excluded)
    for row in rows:
        c = row["case"]
        ids = players([c])
        require(
            len(c["cards"]) == len(ids) == 2 and seen.isdisjoint(ids),
            "Repeated or previously exposed player",
        )
        seen.update(ids)
    return len(seen) - len(excluded)


def final_protocol():
    """Describe the reserved weeks without looking at their inputs or outcomes."""
    import yaml

    plan = yaml.safe_load((ROOT / "configs/final-evaluation.yaml").read_text())
    weeks = plan["weeks"]
    require(
        weeks
        and len(weeks)
        == len(set(weeks))
        == len(set(plan["seeds"]))
        == len(plan["seeds"])
        and min(weeks) >= 20
        and max(weeks) <= 38
        and plan["cases_per_week"] > 0,
        "Invalid final evaluation plan",
    )
    return plan


def reserve():
    data = recorded_splits(read(DATA / "synthetic/rule-tradeoff/manifest.json"))
    data["gw16"] = logged_cases(OUT / "tradeoff/gw16")
    excluded = {p["id"] for items in data.values() for c in items for p in c["cards"]}
    expected = data["gw16"][0]["snapshot"]
    files = sorted((DATA / "processed/2026").glob("gw16-*.json"))
    snapshot = next(
        (s for path in files if (s := load(path))["raw_sha256"] == expected), None
    )
    require(snapshot, "Missing original GW16 snapshot")
    rows = build(snapshot, excluded)
    report = dict(
        snapshot=expected,
        final_protocol=final_protocol(),
        excluded=len(excluded),
        n=len(rows),
        distinct_players=verify(rows, excluded),
        seeds=Counter(r["seed"] for r in rows),
        sha256=digest(rows),
        prompt_hash=digest([prompt(r["case"]) for r in rows]),
        multiple=sum(len(eligible(r["case"])) > 1 for r in rows),
    )
    directory = OUT / "reserved" / report["sha256"]
    save(directory / "cases.jsonl", "".join(encode(r) + "\n" for r in rows))
    save(directory / "manifest.json", report)
    return report


if __name__ == "__main__":
    print(reserve())
