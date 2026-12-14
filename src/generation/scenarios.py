"""Real, dated players and simulated squads. No manager account is required."""

from collections import Counter
from functools import lru_cache
from random import Random

from src.core import CFG, digest, index, require
from src.forecast.model import scores
from src.ingest.run import history, load
from src.optimiser.rules import QUOTAS, available, check_move, rank


def sample(players, rng, position=None):
    position = position or rng.randint(1, 4)
    options = [
        p
        for p in players.values()
        if p["element_type"] == position
        and p["status"] in ("i", "d", "s")
        and p["minutes"] > 0
    ]
    if not options:
        options = [
            p
            for p in players.values()
            if p["element_type"] == position and available(p)
        ]
    require(options, "No candidate in requested position")
    out = rng.choice(options)
    pool = [p for p in players.values() if p["minutes"] and available(p) and p != out]
    if len(pool) < 14:
        pool = [p for p in players.values() if available(p) and p != out]
    for _ in range(100):
        chosen = [out]
        clubs = Counter([out["team"]])
        counts = Counter([position])
        rng.shuffle(pool)
        for p in pool:
            if (
                clubs[p["team"]] >= 3
                or counts[p["element_type"]] >= QUOTAS[p["element_type"]]
            ):
                continue
            chosen.append(p)
            clubs[p["team"]] += 1
            counts[p["element_type"]] += 1
            if len(chosen) == 15:
                break
        spare = 1000 - sum(p["now_cost"] for p in chosen)
        if len(chosen) == 15 and spare >= 0:
            picks = [
                dict(
                    id=p["id"],
                    selling_price=p["now_cost"] - rng.choice([0, 0, 0, 1, 2]),
                )
                for p in chosen
            ]
            return dict(
                picks=picks,
                bank=rng.randint(0, min(25, spare)),
                free_transfers=rng.randint(0, 5),
            ), out["id"]
    raise ValueError("Unable to sample a valid squad")


def card(players, row):
    p = players[row["id"]]
    return dict(
        id=p["id"],
        bank=row["bank_after"],
        points=p["total_points"],
        form=float(p["form"]),
        xg=float(p["expected_goals"]),
        xp=row["score"],
    )


def scenario(s, players, squad, out, score, horizon, rng):
    rows, _ = rank(players, squad, out, score)
    if not rows:
        return None
    top = rows[0]
    bank, hit = check_move(players, squad, [out], [top["id"]])
    require(bank == top["bank_after"], "Balance mismatch")
    cards = [card(players, r) for r in rows[:4]]
    rng.shuffle(cards)
    return dict(
        snapshot=s["raw_sha256"],
        gw=s["gw"],
        season=s["season"],
        out=out,
        squad=squad,
        horizon=horizon,
        cards=cards,
        best=card(players, top),
        hit=hit,
    )


@lru_cache(maxsize=12)
def cached(path):
    snap = load(path)
    return (
        snap,
        index(snap["players"]),
        {h: scores(snap, h) for h in range(1, min(4, 39 - snap["gw"]) + 1)},
    )


def cases(season, weeks, count, seed=CFG["seed"]):
    require(0 < count and weeks, "Need positive count and weeks")
    paths = history(season)
    require(
        set(weeks) <= paths.keys(),
        "Missing snapshots. Run python -m src.ingest.run archive",
    )
    made = set()
    for n in range(count * 10):
        rng = Random(f"{seed}-{weeks}-{n}")
        s, players, forecasts = cached(paths[weeks[n % len(weeks)]])
        squad, out = sample(players, rng, (n % 4) + 1)
        h = rng.choice(list(forecasts))
        case = scenario(s, players, squad, out, forecasts[h], h, rng)
        if not case:
            continue
        key = digest([case["snapshot"], out, h, case["cards"]])
        if key in made:
            continue
        made.add(key)
        yield case
        if len(made) == count:
            return
    raise ValueError("Insufficient unique examples")
