"""Synthetic evaluation-only tasks, independent of the planner and its training generator."""

from collections import Counter
from random import Random

from src.core import OUT, digest, encode, require, save

COUNTS = dict(
    arithmetic=150,
    constraint=150,
    comparison=150,
    injury=100,
    multiweek=100,
    conflict=100,
    missing=100,
    counterfactual=100,
    ambiguous=50,
)
VERSION = "holdout-v1"


def example(kind, n):
    rng = Random(f"{VERSION}/{kind}/{n}")
    ids = rng.sample(range(1001, 9999), 3)
    names = ["Test" + str(i) for i in ids]
    options = [dict(id=i, name=name) for i, name in zip(ids, names)]
    bank = rng.randint(0, 35)
    sale = rng.randint(39, 105)
    cost = rng.randint(35, bank + sale)
    values = rng.sample(range(1, 25), 3)
    facts = {}
    template = n % 2
    if kind == "arithmetic":
        facts = dict(bank=bank, sale=sale, cost=cost)
        options = options[:1]
        question = [
            "What bank remains after the purchase?",
            "Sell the player, then buy the replacement. Compute the closing balance.",
        ][template]
        answer = bank + sale - cost
    elif kind == "constraint":
        facts = dict(open_position="MID", budget=bank + sale)
        for i, row in enumerate(options):
            row.update(
                position="MID",
                price=rng.randint(35, bank + sale),
                club_count_after_sale=rng.randint(0, 2),
                owned=False,
            )
            if i:
                field = ["price", "position", "club_count_after_sale", "owned"][
                    (n + i) % 4
                ]
                row[field] = dict(
                    price=bank + sale + 1,
                    position="DEF",
                    club_count_after_sale=3,
                    owned=True,
                )[field]
        question = (
            [
                "Which ID is a legal purchase?",
                "Find the sole eligible ID for the open place.",
            ][template]
            + " Match position, stay within budget and allow at most three per club after buying. Exclude owned players."
        )
        answer = ids[0]
    elif kind == "comparison":
        for row, v in zip(options, values):
            row.update(projected=v, season_points=rng.randint(0, 150))
        question = [
            "Which ID has the highest projection?",
            "Choose the ID with the greatest projected return.",
        ][template]
        answer = ids[values.index(max(values))]
    elif kind == "injury":
        for i, row in enumerate(options):
            row.update(
                available=i == 0,
                projected=sorted(values)[i],
                status=["fit", "injured", "suspended"][i],
            )
        question = [
            "Which ID can play this week?",
            "Filter unavailable players and select the best remaining ID.",
        ][template]
        answer = ids[0]
    elif kind == "multiweek":
        middle = rng.randint(6, 18)
        totals = [
            middle + rng.choice([1, 2, 3, 5, 6]),
            middle,
            middle - rng.randint(1, 4),
        ]
        for row, v in zip(options, totals):
            a, b = sorted(rng.sample(range(v + 1), 2))
            row.update(weeks=[a, b - a, v - b], hit=0)
        options[0]["hit"] = 4
        question = [
            "Which ID maximises the three-week sum after its hit?",
            "Subtract each hit once from the sum of that player's weekly values. Return the winning ID.",
        ][template]
        answer = max(options, key=lambda r: sum(r["weeks"]) - r["hit"])["id"]
    elif kind == "conflict":
        facts = dict(authoritative="deadline_feed")
        for row, v in zip(options, values):
            row.update(deadline_feed=v, rumour=30 - v)
        question = [
            "Use only the authoritative source. Which ID leads?",
            "Sources disagree. Return the highest scorer by the trusted feed.",
        ][template]
        answer = ids[values.index(max(values))]
    elif kind == "missing":
        facts = dict(bank=bank, sale=sale, cost=cost)
        del facts[["bank", "sale", "cost"][n % 3]]
        options = options[:1]
        question = [
            "What is the final bank after one sale and one purchase?",
            "Give the balance after selling and buying.",
        ][template]
        answer = "UNKNOWN"
    elif kind == "counterfactual":
        increase = rng.randint(1, 6)
        facts = dict(
            bank=bank,
            sale=sale,
            cost=cost,
            change=increase if template else -increase,
        )
        if cost + facts["change"] > bank + sale:
            facts["bank"] += increase
        options = options[:1]
        question = [
            "If the price changes by the signed change, compute the new closing bank.",
            "Apply the signed change to purchase cost only. How much cash would remain?",
        ][template]
        answer = facts["bank"] + sale - cost - facts["change"]
    elif kind == "ambiguous":
        options[1]["name"] = names[0]
        facts = dict(selected_name=names[0])
        question = [
            "Which unique ID did the manager mean by the selected name?",
            "Resolve the selected name to exactly one player ID.",
        ][template]
        answer = "AMBIGUOUS"
    else:
        raise ValueError("Unknown category")
    rng.shuffle(options)
    return dict(
        category=kind,
        template=template,
        question=question,
        facts=facts,
        options=options,
        answer=str(answer),
    )


def cases():
    rows = [example(kind, n) for kind, count in COUNTS.items() for n in range(count)]
    require(len({prompt(r) for r in rows}) == sum(COUNTS.values()), "Repeated prompt")
    return rows


def prompt(row):
    return (
        "FPL exercise. Money uses integer tenths. Return only one integer, UNKNOWN for missing evidence, or AMBIGUOUS for multiple identities. "
        + row["question"]
        + " "
        + encode(dict(facts=row["facts"], players=row["options"]))
    )


def manifest(rows):
    return dict(
        version=VERSION,
        sha256=digest(rows),
        counts=Counter(r["category"] for r in rows),
        templates=len({r["question"] for r in rows}),
        synthetic_names=len({p["name"] for r in rows for p in r["options"]}),
        seasons=[],
        answer_positions=Counter(
            next(i for i, p in enumerate(r["options"]) if str(p["id"]) == r["answer"])
            for r in rows
            if r["category"]
            in {"constraint", "comparison", "injury", "multiweek", "conflict"}
        ),
    )


if __name__ == "__main__":
    rows = cases()
    save(OUT / "challenge.jsonl", "".join(encode(r) + "\n" for r in rows))
    save(OUT / "challenge.json", manifest(rows))
    print(manifest(rows))
