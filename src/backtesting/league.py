"""Local virtual squads. Historical replays never write to the live decision table."""

import argparse
import json
from datetime import datetime
from random import Random

from src.backtesting.decisions import lineup, points
from src.core import CFG, DATA, OUT, digest, encode, index, now, read, require, save
from src.forecast.model import scores
from src.generation.scenarios import sample
from src.ingest.run import history, latest, load
from src.optimiser.rules import available, check_move, rank, validate
from src.tracking import connection, source

POLICIES = ("total_points", "form", "projection")


def initial(players, *, seed=CFG["seed"], position=3):
    squad, _ = sample(players, Random(seed), position)
    bought = {p["id"]: players[p["id"]]["now_cost"] for p in squad["picks"]}
    return dict(
        purchases=[list(pair) for pair in sorted(bought.items())],
        bank=1000 - sum(bought.values()),
        free_transfers=1,
    )


def sale(price, paid):
    return min(price, paid + (price - paid) // 2)


def roster(players, state):
    bought = dict(state["purchases"])
    squad = dict(
        picks=[
            dict(id=i, selling_price=sale(players[i]["now_cost"], paid))
            for i, paid in bought.items()
        ],
        bank=state["bank"],
        free_transfers=state["free_transfers"],
    )
    validate(players, squad)
    return squad


def choose(players, state, values, gw, *, force=None):
    bought = dict(state["purchases"])
    squad = roster(players, state)
    weekly = {i: {gw: v} for i, v in values.items()}
    ids = set(bought)
    best = lineup(players, ids, weekly, gw)
    outs, ins = [], []
    # With one transfer the best legal replacement per sale suffices for XI utility.
    for out in sorted(ids) if force is None else ():
        rows, _ = rank(players, squad, out, values)
        if not rows or not squad["free_transfers"]:
            continue
        incoming = rows[0]["id"]
        candidate = lineup(players, ids - {out} | {incoming}, weekly, gw)
        if candidate["projected"] > best["projected"]:
            best, outs, ins = candidate, [out], [incoming]
    if force is not None:
        outs, ins = force
        best = lineup(players, ids - set(outs) | set(ins), weekly, gw)
    bank, hit = check_move(players, squad, outs, ins)
    for i in outs:
        del bought[i]
    for i in ins:
        bought[i] = players[i]["now_cost"]
    after = dict(
        purchases=[list(pair) for pair in sorted(bought.items())],
        bank=bank,
        free_transfers=min(5, squad["free_transfers"] - len(ins) + 1),
    )
    best["utility"] = best.pop("projected")
    return dict(before=state, outs=outs, ins=ins, hit=hit, after=after, lineup=best)


def policy_scores(s, players, policy):
    gw = s["gw"]
    values = scores(s, 1, policy)
    if policy != "projection":
        playing = {
            f[k]
            for f in s["fixtures"]
            if f["event"] == gw
            for k in ("team_h", "team_a")
        }
        for i, p in players.items():
            if not available(p) or p["team"] not in playing:
                values[i] = 0
    return values


def decide(s, previous=None, *, resume=False, start=None):
    players = index(s["players"])
    gw = s["gw"]
    missed = []
    if previous:
        missed = list(range(previous["gw"] + 1, gw))
        require(
            previous["season"] == s["season"]
            and previous["gw"] < gw
            and (resume or not missed),
            "Missing weekly decision",
        )
        require(set(previous["choices"]) == set(POLICIES), "Changed policies")
    elif start is None:
        start = initial(players)
    choices = {}
    for policy in POLICIES:
        state = previous["choices"][policy]["after"] if previous else start
        if missed:
            # No simulated decisions or points for missed deadlines. Carry the
            # untouched squad and credit the normal weekly transfer allowance.
            state = state | dict(
                free_transfers=min(5, state["free_transfers"] + len(missed))
            )
        values = policy_scores(s, players, policy)
        choices[policy] = choose(players, state, values, gw)
    return dict(
        season=s["season"],
        gw=gw,
        captured=s["captured"],
        deadline=s["deadline"],
        snapshot=s["raw_sha256"],
        choices=choices,
        missed=missed,
    )


def standings(records, season):
    totals = {p: 0 for p in (records[0]["choices"] if records else POLICIES)}
    weeks = []
    pending = []
    for record in records:
        require(record["choices"].keys() == totals.keys(), "Changed policies")
        gw = record["gw"]
        path = DATA / "raw" / str(season) / "results" / f"{gw}.json"
        if not path.exists():
            pending.append(gw)
            continue
        rows = index(read(path)["players"])
        results = {gw: {i: r["stats"]["total_points"] for i, r in rows.items()}}
        scored = {}
        for policy, choice in record["choices"].items():
            scored[policy] = points(choice["lineup"], results) - choice["hit"]
            totals[policy] += scored[policy]
        weeks.append(
            dict(
                gw=gw,
                points=scored,
                cumulative=totals.copy(),
                outcome_hash=digest(results),
            )
        )
    return dict(season=season, totals=totals, weeks=weeks, pending=pending)


def replay(season):
    decisions = []
    for gw, path in history(season).items():
        if not (DATA / "raw" / str(season) / "results" / f"{gw}.json").exists():
            continue
        decisions.append(decide(load(path), decisions[-1] if decisions else None))
    require(decisions, "No completed snapshots")
    return dict(mode="historical", decisions=decisions, **standings(decisions, season))


def records(db, season):
    db.execute("""CREATE TABLE IF NOT EXISTS league (
        season INTEGER, gw INTEGER, record TEXT NOT NULL, PRIMARY KEY(season,gw))""")
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT record FROM league WHERE season=? ORDER BY gw", (season,)
        )
    ]


def freeze(s, *, resume=False):
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        saved = records(db, s["season"])
        previous = saved[-1] if saved else None
        if previous and previous["gw"] == s["gw"]:
            return previous
        row = decide(s, previous, resume=resume)
        row["source"] = source()
        timestamp = now()
        require(
            datetime.fromisoformat(s["captured"])
            <= timestamp
            < datetime.fromisoformat(s["deadline"]),
            "Outside pre-deadline window",
        )
        row["frozen"] = timestamp.isoformat()
        db.execute(
            "INSERT INTO league VALUES (?,?,?)", (s["season"], s["gw"], encode(row))
        )
        return row


def report(season):
    with connection() as db:
        saved = records(db, season)
    result = dict(
        mode="live",
        decisions=saved,
        missed=[g for row in saved for g in row.get("missed", [])],
        **standings(saved, season),
    )
    save(OUT / f"league-live-{season}.json", result)
    return result


def enabled(season):
    return (OUT / f"league-{season}.enabled").is_file()


def scheduled_leagues(season):
    jobs = [(scheduled, report)] if enabled(season) else []
    if (OUT / f"horizon-{season}.enabled").is_file():
        from src.backtesting import horizon_live

        jobs.append((horizon_live.scheduled, horizon_live.report))
    return jobs


def scheduled(s):
    """Retry a missed freeze even when the most recent capture is still fresh."""
    remaining = (datetime.fromisoformat(s["deadline"]) - now()).total_seconds()
    if 0 < remaining <= 3600:
        freeze(s, resume=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=["replay", "freeze", "report", "enable", "disable"]
    )
    parser.add_argument("--season", type=int, default=2026)
    args = parser.parse_args()
    season = args.season
    flag = OUT / f"league-{season}.enabled"
    if args.action == "replay":
        result = replay(season)
        save(OUT / f"league-replay-{season}.json", result)
    else:
        if args.action == "freeze":
            s = load(latest())
            require(s["season"] == season, "Wrong season")
            freeze(s)
        if args.action == "enable":
            save(flag, now().isoformat())
        if args.action == "disable":
            flag.unlink(missing_ok=True)
        result = report(season)
    print(
        result["mode"],
        len(result["weeks"]),
        "scored",
        result["totals"],
        "pending",
        result["pending"],
    )
