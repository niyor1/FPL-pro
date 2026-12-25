"""Freeze one decision per deadline, then score only completed gameweeks locally."""

import argparse
import json
from datetime import datetime
from hashlib import sha256

from threadpoolctl import threadpool_limits

from src.backtesting.decisions import points
from src.backtesting.forecast_league import SQUADS, decision, summarize
from src.backtesting.horizon_league import (
    METHODS,
    errors,
    outcomes,
    projections,
    starts,
)
from src.core import DATA, OUT, ROOT, digest, encode, index, now, require, save
from src.forecast.horizon import MODEL, REPORT, batches, predict, trained
from src.forecast.season import context
from src.ingest.run import history, load
from src.tracking import connection

YEAR = 2026
FLAG = OUT / f"horizon-{YEAR}.enabled"
POLICIES = ("hold", *METHODS)


def protocol():
    """Keep model weights and decision logic fixed across the forward comparison."""
    files = (
        "backtesting/closed_loop",
        "backtesting/decisions",
        "backtesting/league",
        "backtesting/forecast_league",
        "backtesting/horizon_league",
        "backtesting/horizon_live",
        "optimiser/plan",
        "optimiser/rules",
    )
    return dict(
        model=sha256(MODEL.read_bytes()).hexdigest(),
        policy=digest({f: (ROOT / "src" / f"{f}.py").read_text() for f in files}),
        primary="direct_4_minus_adjusted_4",
        first=17,
        last=38,
        squads=SQUADS,
    )


def records(db):
    db.execute("""CREATE TABLE IF NOT EXISTS horizon (
        season INTEGER, gw INTEGER, record TEXT NOT NULL, PRIMARY KEY(season,gw))""")
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT record FROM horizon WHERE season=? ORDER BY gw", (YEAR,)
        )
    ]


def decide(s, rows, previous):
    g = s["gw"]
    players = index(s["players"])
    weekly = projections(g, rows)
    missed = list(range(previous["gw"] + 1 if previous else 17, g))
    if previous:
        initial = [
            {k: v["after"] for k, v in squad.items()} for squad in previous["squads"]
        ]
    else:
        initial = [dict.fromkeys(POLICIES, start) for start in starts(s)]
    squads = []
    for before in initial:
        squad = {}
        for method in POLICIES:
            state = before[method]
            if previous and missed:
                state = state | dict(
                    free_transfers=min(5, state["free_transfers"] + len(missed))
                )
            hold = method == "hold"
            after, line, held = decision(
                YEAR, g, players, weekly["baseline" if hold else method], state, hold
            )
            squad[method] = dict(before=state, after=after, line=line, held=held)
        squads.append(squad)
    return dict(squads=squads, missed=missed)


def check_window(s):
    g = s["gw"]
    require(s["season"] == YEAR and 17 <= g <= 38, "Outside forward evaluation")
    clock = now()
    require(
        datetime.fromisoformat(s["captured"])
        <= clock
        < datetime.fromisoformat(s["deadline"]),
        "Outside pre-deadline window",
    )
    require(
        not (DATA / f"raw/{YEAR}/results/{g}.json").exists(), "Result already recorded"
    )
    return clock


def freeze(s):
    """Compute outside the write transaction, then check the deadline again under lock."""
    g = s["gw"]
    require(s["season"] == YEAR, "Wrong season")
    with connection() as db:
        saved = records(db)
    if saved and saved[-1]["gw"] == g:
        return saved[-1]
    check_window(s)
    previous = saved[-1] if saved else None
    require(not previous or previous["gw"] < g, "Cannot backfill a past decision")
    settings = protocol()
    require(
        not previous or previous["protocol"] == settings, "Forward protocol changed"
    )
    paths = history(YEAR)
    current, prior = context(g, paths)
    require(current == s and g == max(paths), "Expected latest saved capture")
    with threadpool_limits(limits=1):
        models, meta = trained()
        forecasts = predict(models, batches(s, prior))
        result = decide(s, forecasts, previous)
    require(settings == protocol(), "Changed during freeze")
    result.update(
        season=YEAR,
        gw=g,
        captured=s["captured"],
        deadline=s["deadline"],
        snapshot=s["raw_sha256"],
        prior=digest(prior),
        protocol=settings,
        model=meta,
        forecasts=forecasts,
    )
    with connection() as db:
        db.execute("BEGIN IMMEDIATE")
        latest = records(db)
        if latest and latest[-1]["gw"] == g:
            return latest[-1]
        require(latest == saved, "Concurrent forward decision")
        result["frozen"] = check_window(s).isoformat()
        db.execute("INSERT INTO horizon VALUES (?,?,?)", (YEAR, g, encode(result)))
    return result


def standings(saved, results):
    runs = [{method: [] for method in POLICIES} for _ in range(SQUADS)]
    scored = []
    for record in saved:
        g = record["gw"]
        if g not in results:
            continue
        scored.append(g)
        for run, squad in zip(runs, record["squads"], strict=True):
            for method in POLICIES:
                choice = squad[method]
                line = choice["line"]
                net = points(line, results) - line["hit"]
                run[method].append(
                    line
                    | dict(
                        net=net,
                        captain_points=results[g][line["captain"]],
                        gain=net - points(choice["held"], results),
                    )
                )
    table = summarize(runs) if scored else {}
    if len(scored) == 1:
        # Resampling a single deadline gives a misleading zero-width interval.
        for pair in table["paired"].values():
            pair["ci95"] = None
    forecasts = {r["gw"]: r["forecasts"] for r in saved}
    return dict(
        scored=scored,
        pending=[g for g in forecasts if g not in results],
        missed=[g for r in saved for g in r["missed"]],
        active_errors=errors(forecasts, results),
        **table,
    )


def report(season=YEAR):
    require(season == YEAR, "Wrong season")
    with connection() as db:
        saved = records(db)
    results = {}
    for record in saved:
        g = record["gw"]
        require(
            record["protocol"] == saved[0]["protocol"]
            and datetime.fromisoformat(record["captured"])
            <= datetime.fromisoformat(record["frozen"])
            < datetime.fromisoformat(record["deadline"]),
            "Invalid freeze time or mixed protocols",
        )
        if (
            now() >= datetime.fromisoformat(record["deadline"])
            and (DATA / f"raw/{YEAR}/results/{g}.json").exists()
        ):
            results[g] = outcomes(g)
    result = dict(
        season=YEAR,
        enabled=FLAG.exists(),
        protocol=saved[0]["protocol"] if saved else None,
        decisions=[
            dict(
                gw=r["gw"],
                captured=r["captured"],
                frozen=r["frozen"],
                deadline=r["deadline"],
                digest=digest(r),
            )
            for r in saved
        ],
        result_digest=digest(results),
        **standings(saved, results),
    )
    save(REPORT / "forward.json", result)
    return result


def scheduled(s):
    remaining = (datetime.fromisoformat(s["deadline"]) - now()).total_seconds()
    if 0 < remaining <= 3600:
        freeze(s)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["enable", "disable", "freeze", "report"])
    action = parser.parse_args().action
    if action == "enable":
        trained()
        save(FLAG, now().isoformat())
    elif action == "disable":
        FLAG.unlink(missing_ok=True)
    elif action == "freeze":
        paths = history(YEAR)
        require(paths, "No saved captures")
        freeze(load(paths[max(paths)]))
    print(json.dumps(report(), indent=2))


if __name__ == "__main__":
    main()
